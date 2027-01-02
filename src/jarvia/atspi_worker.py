"""Reads and uses the windows of the desktop through AT-SPI, the interface of screen readers.

The Python of Jarvia has no `gi`, so `jarvia.browser_linux` and `jarvia.app_linux` run this file
with the Python of the system. It reads one request as JSON on standard input and writes one
answer as JSON:

    {"action": "tabs"}                      -> {"items": [...]}
    {"action": "items"}                     -> {"items": [...]}
    {"action": "press", "item": {...}}      -> {"title": "the title of the window"}
    {"action": "focus", "item": {...}}      -> {"active": true}
    {"action": "programs"}                  -> {"programs": [...]}
    anything that fails                     -> {"error": "one sentence for the owner"}

Without `"program"`, `items`, `press` and `focus` work on the browser. With
`"program": {"index": 3, "name": "a program"}`, they work on that program of the desktop.

It uses only the standard library and `gi.repository.Atspi`, and imports nothing of `jarvia`.
"""

import json
import sys
import time

MOST_NODES = 10_000
SECONDS_UNTIL_A_PRESS_HAS_AN_EFFECT = 0.3
SECONDS_UNTIL_THE_FOCUS_HAS_MOVED = 0.1

DOCUMENT_ROLE = "document web"
TAB_ROLE = "page tab"
PASSWORD_ROLE = "password text"
PASSWORD_MARK = "password"
ITEM_ROLES = frozenset(
    [
        "push button",
        "button",
        "link",
        "entry",
        "combo box",
        "check box",
        "radio button",
        "menu item",
        "toggle button",
        "slider",
        TAB_ROLE,
        PASSWORD_ROLE,
    ]
)
PROGRAM_ITEM_ROLES = ITEM_ROLES | frozenset(["list item", "tree item", "spin button", "text"])
TERMINAL_ROLE = "terminal"
# The desk of `jarvia run` sets this name, so that the helper never presses its own buttons.
JARVIA_PROGRAM_NAME = "jarvia"

MISSING_GI_MESSAGE = (
    "Jarvia cannot read the windows, because the packages python-gobject and at-spi2-core "
    "are missing."
)
NO_READABLE_WINDOW_MESSAGE = (
    "The browser does not show its pages to Jarvia. Start it with "
    "--force-renderer-accessibility, or use the screen."
)
CHANGED_PAGE_MESSAGE = "The page has changed. Read it again."
CHANGED_WINDOW_MESSAGE = "The window has changed. Read it again."


def main() -> None:
    request = json.loads(sys.stdin.read())
    try:
        desktop = atspi_desktop()
    except (ImportError, ValueError):
        answer = {"error": MISSING_GI_MESSAGE}
    else:
        answer = answer_request(desktop, request)
    print(json.dumps(answer))


def answer_request(desktop, request: dict) -> dict:
    """The answer to one request. `desktop` is the root node of AT-SPI, or a fake of it."""
    program = request.get("program")
    if program is not None:
        return answer_program_request(desktop, request, program)
    try:
        action = request["action"]
        if action == "tabs":
            return {"items": tabs(desktop)}
        if action == "items":
            return {"items": page_items(desktop)}
        if action == "programs":
            return {"programs": programs(desktop)}
        if action in ("press", "focus"):
            return act_on_item(desktop, action, request["item"])
        return {"error": f"The browser worker knows no action {action}."}
    except PageChanged:
        return {"error": CHANGED_PAGE_MESSAGE}
    except NoReadableWindow:
        return {"error": NO_READABLE_WINDOW_MESSAGE}
    except Exception as error:
        return {"error": f"Jarvia could not use the browser: {error}"}


def answer_program_request(desktop, request: dict, program: dict) -> dict:
    try:
        action = request["action"]
        program_node = program_at(desktop, program)
        if action == "items":
            return {"items": program_items(program_node, program["index"])}
        if action in ("press", "focus"):
            return act_on_item(desktop, action, request["item"])
        return {"error": f"The worker knows no action {action} for a program."}
    except PageChanged:
        return {"error": CHANGED_WINDOW_MESSAGE}
    except Exception as error:
        return {"error": f"Jarvia could not use the program: {error}"}


def act_on_item(desktop, action: str, item: dict) -> dict:
    node = node_of_item(desktop, item)
    if action == "press":
        node.press()
        time.sleep(SECONDS_UNTIL_A_PRESS_HAS_AN_EFFECT)
        return {"title": window_of_item(desktop, item).name()}
    node.focus()
    time.sleep(SECONDS_UNTIL_THE_FOCUS_HAS_MOVED)
    return {"active": window_of_item(desktop, item).is_active()}


class PageChanged(Exception):
    pass


class NoReadableWindow(Exception):
    pass


def programs(desktop) -> list[dict]:
    """Each program with at least one window, without Jarvia itself."""
    found = []
    for program_index, program in children(desktop):
        window_titles = [window.name() for _, window in children(program)]
        if window_titles and not is_jarvia(program):
            program_name = program.name()
            found.append({"index": program_index, "name": program_name, "windows": window_titles})
    return found


def is_jarvia(program) -> bool:
    return program.name().casefold() == JARVIA_PROGRAM_NAME


def program_at(desktop, program: dict):
    """The program at the index, if it still has the name, and if it is not Jarvia."""
    node = node_at(desktop, [program["index"]])
    if node.name() != program["name"] or is_jarvia(node):
        raise PageChanged()
    return node


def program_items(program, program_index: int) -> list[dict]:
    found = []
    for window_index, window in children(program):
        window_path = [program_index, window_index]
        in_terminal = False
        window_items = []
        for node, path, _ in walk(window, window_path):
            role = node.role()
            in_terminal = in_terminal or role == TERMINAL_ROLE
            if role in PROGRAM_ITEM_ROLES and node.name() and node.is_showing():
                window_items.append((node, path))
        for node, path in window_items:
            item = item_of(node, path, window, selected=node.is_selected())
            found.append({**item, "can_press": node.has_action(), "in_terminal": in_terminal})
    return numbered(found)


def tabs(desktop) -> list[dict]:
    found = []
    for window, window_path in browser_windows(desktop):
        for node, path, inside_document in walk(window, window_path):
            if node.role() == TAB_ROLE and not inside_document:
                found.append(item_of(node, path, window, selected=node.is_selected()))
    return numbered(found)


def page_items(desktop) -> list[dict]:
    found = []
    for window, window_path in browser_windows(desktop):
        for node, path, inside_document in walk(window, window_path):
            if inside_document and is_item(node):
                found.append(item_of(node, path, window, selected=False))
    return numbered(found)


def browser_windows(desktop) -> list[tuple]:
    """The windows, with their paths, that show a page and have a tab bar outside it.

    This is not bound to the name of one browser. A browser that was started without
    `--force-renderer-accessibility` is a program without windows. A program with tabs but
    without a page, such as a file manager, is no browser.
    """
    windows = []
    for program_index, program in children(desktop):
        for window_index, window in children(program):
            window_path = [program_index, window_index]
            if is_a_browser_window(window, window_path):
                windows.append((window, window_path))
    if not windows:
        raise NoReadableWindow()
    return windows


def is_a_browser_window(window, window_path: list[int]) -> bool:
    has_a_tab_bar = False
    has_a_page = False
    for node, _, inside_document in walk(window, window_path):
        role = node.role()
        has_a_tab_bar = has_a_tab_bar or (role == TAB_ROLE and not inside_document)
        has_a_page = has_a_page or role == DOCUMENT_ROLE
        if has_a_tab_bar and has_a_page:
            return True
    return False


def walk(top, top_path: list[int]):
    """Each node below `top`, with its path and whether it lies inside a page.

    A child can be gone, because a window can close during the walk; it is skipped. The walk
    stops after `MOST_NODES` nodes.
    """
    waiting = [(top, top_path, False)]
    visited = 0
    while waiting and visited < MOST_NODES:
        node, path, inside_document = waiting.pop()
        visited += 1
        yield node, path, inside_document
        below_a_document = inside_document or node.role() == DOCUMENT_ROLE
        below = [(child, path + [index], below_a_document) for index, child in children(node)]
        waiting.extend(reversed(below))


def children(node) -> list[tuple]:
    present = []
    for index in range(node.child_count()):
        child = node.child(index)
        if child is not None:
            present.append((index, child))
    return present


def is_item(node) -> bool:
    return node.role() in ITEM_ROLES and bool(node.name()) and node.is_showing()


def item_of(node, path: list[int], window, selected: bool) -> dict:
    """What the helper may see of one node: never the content of a field."""
    role = node.role()
    return {
        "role": PASSWORD_MARK if role == PASSWORD_ROLE else role,
        "name": node.name(),
        "path": path,
        "window_title": window.name(),
        "selected": selected,
    }


def numbered(items: list[dict]) -> list[dict]:
    return [{"number": number, **item} for number, item in enumerate(items, start=1)]


def node_of_item(desktop, item: dict):
    """The node at the path of the item, if it still has the role and the name of the item."""
    node = node_at(desktop, item["path"])
    expected_role = PASSWORD_ROLE if item["role"] == PASSWORD_MARK else item["role"]
    if node.role() != expected_role or node.name() != item["name"]:
        raise PageChanged()
    return node


def window_of_item(desktop, item: dict):
    return node_at(desktop, item["path"][:2])


def node_at(desktop, path: list[int]):
    node = desktop
    for index in path:
        if index >= node.child_count():
            raise PageChanged()
        node = node.child(index)
        if node is None:
            raise PageChanged()
    return node


def atspi_desktop():
    import gi

    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    return AtspiNode(Atspi.get_desktop(0), Atspi)


class AtspiNode:
    """One accessible of AT-SPI, with only the questions that this worker asks."""

    def __init__(self, accessible, atspi) -> None:
        self._accessible = accessible
        self._atspi = atspi

    def role(self) -> str:
        return self._ask(self._accessible.get_role_name, "")

    def name(self) -> str:
        return self._ask(self._accessible.get_name, "") or ""

    def child_count(self) -> int:
        return self._ask(self._accessible.get_child_count, 0)

    def child(self, index: int):
        child = self._ask(lambda: self._accessible.get_child_at_index(index), None)
        return None if child is None else AtspiNode(child, self._atspi)

    def is_showing(self) -> bool:
        return self._has_state(self._atspi.StateType.SHOWING)

    def is_selected(self) -> bool:
        return self._has_state(self._atspi.StateType.SELECTED)

    def is_active(self) -> bool:
        return self._has_state(self._atspi.StateType.ACTIVE)

    def has_action(self) -> bool:
        def count_actions() -> int:
            action = self._accessible.get_action_iface()
            return 0 if action is None else action.get_n_actions()

        return self._ask(count_actions, 0) > 0

    def press(self) -> None:
        self._accessible.do_action(0)

    def focus(self) -> None:
        self._accessible.grab_focus()

    def _has_state(self, state) -> bool:
        return self._ask(lambda: self._accessible.get_state_set().contains(state), False)

    @staticmethod
    def _ask(question, when_gone):
        # A node whose window has closed answers with an error of GLib; it counts as gone.
        try:
            return question()
        except Exception:
            return when_gone


if __name__ == "__main__":
    main()

from jarvia.atspi_worker import (
    CHANGED_PAGE_MESSAGE,
    CHANGED_WINDOW_MESSAGE,
    NO_READABLE_WINDOW_MESSAGE,
    answer_request,
)


class FakeNode:
    """One node of a made-up AT-SPI tree. A child of None is a node that is gone."""

    def __init__(
        self,
        role,
        name="",
        children=(),
        showing=True,
        selected=False,
        active=True,
        text="",
        has_action=True,
    ):
        self._role = role
        self._name = name
        self._children = list(children)
        self._showing = showing
        self._selected = selected
        self._active = active
        self.text = text
        self._has_action = has_action
        self.presses = 0
        self.focuses = 0

    def role(self):
        return self._role

    def name(self):
        return self._name

    def child_count(self):
        return len(self._children)

    def child(self, index):
        return self._children[index]

    def is_showing(self):
        return self._showing

    def is_selected(self):
        return self._selected

    def is_active(self):
        return self._active

    def has_action(self):
        return self._has_action

    def press(self):
        self.presses += 1

    def focus(self):
        self.focuses += 1


def browser(*page_nodes, tabs=None, window_title="Made-up video - Browser", active=True):
    """A desktop with one browser program, whose window has a tab bar and one page."""
    tab_bar = FakeNode(
        "page tab list",
        children=tabs
        or [
            FakeNode("page tab", "Made-up video", selected=True),
            FakeNode("page tab", "Made-up news"),
        ],
    )
    page = FakeNode("document web", "Made-up video", children=page_nodes)
    window = FakeNode("frame", window_title, children=[tab_bar, page], active=active)
    return FakeNode("desktop frame", children=[FakeNode("application", "browser", [window])])


def names(answer):
    return [item["name"] for item in answer["items"]]


def test_a_hidden_item_is_left_out():
    desktop = browser(
        FakeNode("push button", "Play"),
        FakeNode("push button", "Settings", showing=False),
        FakeNode("push button", ""),
        FakeNode("paragraph", "Some text"),
    )

    assert names(answer_request(desktop, {"action": "items"})) == ["Play"]


def test_a_child_that_is_gone_is_skipped():
    desktop = browser(None, FakeNode("link", "Next video"))

    assert names(answer_request(desktop, {"action": "items"})) == ["Next video"]


def test_a_changed_item_is_not_pressed():
    play = FakeNode("push button", "Play")
    desktop = browser(play)
    [item] = answer_request(desktop, {"action": "items"})["items"]

    changed_item = {**item, "name": "Pause"}
    answer = answer_request(desktop, {"action": "press", "item": changed_item})

    assert answer == {"error": CHANGED_PAGE_MESSAGE}
    assert play.presses == 0


def test_an_item_that_is_the_same_is_pressed_and_gives_the_title():
    play = FakeNode("push button", "Play")
    desktop = browser(play)
    [item] = answer_request(desktop, {"action": "items"})["items"]

    answer = answer_request(desktop, {"action": "press", "item": item})

    assert answer == {"title": "Made-up video - Browser"}
    assert play.presses == 1


def test_the_content_of_a_field_is_never_returned():
    desktop = browser(
        FakeNode("entry", "Search", text="a secret search"),
        FakeNode("password text", "Password", text="a secret password"),
    )

    answer = answer_request(desktop, {"action": "items"})

    assert "secret" not in str(answer)
    assert [item["role"] for item in answer["items"]] == ["entry", "password"]


def test_a_tab_inside_the_page_is_not_a_browser_tab():
    desktop = browser(FakeNode("page tab", "Comments"))

    tabs = answer_request(desktop, {"action": "tabs"})["items"]

    assert [(tab["name"], tab["selected"]) for tab in tabs] == [
        ("Made-up video", True),
        ("Made-up news", False),
    ]
    assert names(answer_request(desktop, {"action": "items"})) == ["Comments"]


def test_a_program_without_windows_is_skipped():
    desktop = browser(FakeNode("link", "Home"))
    desktop._children.insert(0, FakeNode("application", "a browser without the option"))

    assert names(answer_request(desktop, {"action": "tabs"})) == ["Made-up video", "Made-up news"]


def test_only_programs_without_a_tab_bar_name_the_start_option():
    desktop = FakeNode(
        "desktop frame",
        children=[
            FakeNode("application", "a browser without the option"),
            FakeNode("application", "an editor", [FakeNode("frame", "A made-up file")]),
        ],
    )

    assert answer_request(desktop, {"action": "tabs"}) == {"error": NO_READABLE_WINDOW_MESSAGE}


def test_a_window_with_tabs_but_without_a_page_is_no_browser():
    file_manager_window = FakeNode(
        "frame",
        "Made-up folder",
        children=[FakeNode("page tab list", children=[FakeNode("page tab", "Made-up folder")])],
    )
    desktop = browser(FakeNode("link", "Home"))
    desktop._children.append(FakeNode("application", "a file manager", [file_manager_window]))

    assert names(answer_request(desktop, {"action": "tabs"})) == ["Made-up video", "Made-up news"]


def test_focus_says_whether_the_window_is_in_front():
    search = FakeNode("entry", "Search")
    desktop = browser(search, active=False)
    [item] = answer_request(desktop, {"action": "items"})["items"]

    assert answer_request(desktop, {"action": "focus", "item": item}) == {"active": False}
    assert search.focuses == 1


def desktop_of(*programs):
    return FakeNode("desktop frame", children=programs)


def settings_program(*window_nodes, name="made-up settings", title="Made-up Settings"):
    return FakeNode("application", name, [FakeNode("frame", title, children=window_nodes)])


def program_items(desktop, index, name):
    request = {"action": "items", "program": {"index": index, "name": name}}
    return answer_request(desktop, request)


def test_programs_without_windows_are_left_out():
    desktop = desktop_of(
        FakeNode("application", "a program without windows"),
        settings_program(FakeNode("push button", "Apply")),
    )

    assert answer_request(desktop, {"action": "programs"}) == {
        "programs": [{"index": 1, "name": "made-up settings", "windows": ["Made-up Settings"]}]
    }


def test_jarvias_own_window_is_left_out():
    jarvia = settings_program(FakeNode("push button", "Mute"), name="Jarvia", title="Jarvia")
    desktop = desktop_of(jarvia, settings_program(FakeNode("push button", "Apply")))

    listed = answer_request(desktop, {"action": "programs"})["programs"]

    assert [program["name"] for program in listed] == ["made-up settings"]
    assert program_items(desktop, 0, "Jarvia") == {"error": CHANGED_WINDOW_MESSAGE}


def test_an_item_without_an_action_is_marked():
    desktop = desktop_of(
        settings_program(
            FakeNode("push button", "Apply"),
            FakeNode("list item", "Made-up page", has_action=False),
            FakeNode("label", "Some text"),
        )
    )

    items = program_items(desktop, 0, "made-up settings")["items"]

    assert [(item["name"], item["can_press"]) for item in items] == [
        ("Apply", True),
        ("Made-up page", False),
    ]


def test_an_item_of_a_program_is_pressed_by_its_path():
    apply = FakeNode("push button", "Apply")
    desktop = desktop_of(FakeNode("application", "an editor"), settings_program(apply))
    [item] = program_items(desktop, 1, "made-up settings")["items"]

    program = {"index": 1, "name": "made-up settings"}
    answer = answer_request(desktop, {"action": "press", "item": item, "program": program})

    assert answer == {"title": "Made-up Settings"}
    assert apply.presses == 1


def test_a_program_that_moved_is_not_read():
    desktop = desktop_of(settings_program(FakeNode("push button", "Apply")))

    assert program_items(desktop, 0, "another program") == {"error": CHANGED_WINDOW_MESSAGE}


def test_an_item_in_a_terminal_window_is_marked():
    terminal = settings_program(
        FakeNode("push button", "New Tab"), FakeNode("terminal"), name="made-up terminal"
    )

    [item] = program_items(desktop_of(terminal), 0, "made-up terminal")["items"]

    assert item["in_terminal"] is True

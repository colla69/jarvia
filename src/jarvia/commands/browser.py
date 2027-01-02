"""`jarvia browser`: the helper session reads and uses the open tabs of the browser by name.

`tabs` and `read` save what they list in `screen/browser-items.json` of the helper folder. The
numbers of `tab`, `press` and `type` refer to that file.
"""

import argparse
import sys

from jarvia.browser_control import (
    TAB_ROLE,
    BrowserError,
    PageItem,
    browser_of_this_system,
)
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._named_items import ItemError, SavedItems, focus_field, print_items
from jarvia.helper import HelperError
from jarvia.screen_control import ScreenControl, ScreenError, desktop_of_this_system
from jarvia.screen_stop import refuse_when_stopped

EXIT_BROWSER_ERROR = 1
NOT_IN_FRONT_MESSAGE = "The browser is not in front. Click the field on the screen first."
SAVED_ITEMS = SavedItems(
    "browser-items.json", PageItem, "jarvia browser tabs or read", "Read the page again."
)


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "browser", help="read and use the open tabs of the browser by name"
    )
    actions = parser.add_subparsers(dest="action", title="actions")
    actions.add_parser("tabs", help="list the open tabs, with a number for each")
    selecting = actions.add_parser("tab", help="select a tab by its number")
    selecting.add_argument("number", type=int, help="a number that `tabs` printed")
    reading = actions.add_parser("read", help="list the items that show in the page")
    reading.add_argument("words", nargs="*", help="only the items whose name holds these words")
    pressing = actions.add_parser("press", help="press an item by its number")
    pressing.add_argument("number", type=int, help="a number that `read` printed")
    typing = actions.add_parser("type", help="write a text into a field")
    typing.add_argument("number", type=int, help="a number that `read` printed")
    typing.add_argument("text", nargs="+", help="the text")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one browser action. After `jarvia screen stop`, every action is refused."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    try:
        refuse_when_stopped()
        if arguments.action == "tabs":
            print_tabs(browser_of_this_system().tabs())
        elif arguments.action == "tab":
            select_tab(SAVED_ITEMS.item(arguments.number))
        elif arguments.action == "read":
            print_page(browser_of_this_system().items(), arguments.words)
        elif arguments.action == "press":
            print(browser_of_this_system().press(SAVED_ITEMS.item(arguments.number)))
        else:
            type_into(SAVED_ITEMS.item(arguments.number), " ".join(arguments.text))
    except (BrowserError, ItemError, ScreenError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_BROWSER_ERROR
    return EXIT_OK


def print_tabs(tabs: list[PageItem]) -> None:
    SAVED_ITEMS.save(tabs)
    for tab in tabs:
        mark = " (open)" if tab.is_selected else ""
        print(f"{tab.number} {tab.name}{mark}")


def select_tab(item: PageItem) -> None:
    if item.role != TAB_ROLE:
        raise BrowserError(f"Number {item.number} is not a tab. Run jarvia browser tabs first.")
    browser_of_this_system().press(item)


def print_page(items: list[PageItem], words: list[str]) -> None:
    SAVED_ITEMS.save(items)
    print_items(items, words, lambda item: f"{item.number} {item.role}: {item.name}")


def type_into(item: PageItem, text: str) -> None:
    focus_field(item, browser_of_this_system().focus, NOT_IN_FRONT_MESSAGE)
    ScreenControl(desktop_of_this_system()).type_text(text, into_terminal=False)

"""`jarvia browser`: the helper session reads and uses the open tabs of the browser by name.

`tabs` and `read` save what they list in `screen/browser-items.json` of the helper folder. The
numbers of `tab`, `press` and `type` refer to that file.
"""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from jarvia.browser_control import (
    PASSWORD_ROLE,
    TAB_ROLE,
    BrowserError,
    PageItem,
    browser_of_this_system,
    matching_items,
)
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.helper import HelperError
from jarvia.screen_control import ScreenControl, ScreenError, desktop_of_this_system
from jarvia.screen_stop import picture_folder, refuse_when_stopped

EXIT_BROWSER_ERROR = 1
ITEMS_FILE_NAME = "browser-items.json"
MOST_LINES = 150
PRIVATE_FILE_MODE = 0o600
PASSWORD_REFUSAL = "Jarvia types no password. The owner types it."
NOT_IN_FRONT_MESSAGE = "The browser is not in front. Click the field on the screen first."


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
            select_tab(saved_item(arguments.number))
        elif arguments.action == "read":
            print_page(browser_of_this_system().items(), arguments.words)
        elif arguments.action == "press":
            print(browser_of_this_system().press(saved_item(arguments.number)))
        else:
            type_into(saved_item(arguments.number), " ".join(arguments.text))
    except (BrowserError, ScreenError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_BROWSER_ERROR
    return EXIT_OK


def print_tabs(tabs: list[PageItem]) -> None:
    save_items(tabs)
    for tab in tabs:
        mark = " (open)" if tab.is_selected else ""
        print(f"{tab.number} {tab.name}{mark}")


def select_tab(item: PageItem) -> None:
    if item.role != TAB_ROLE:
        raise BrowserError(f"Number {item.number} is not a tab. Run jarvia browser tabs first.")
    browser_of_this_system().press(item)


def print_page(items: list[PageItem], words: list[str]) -> None:
    save_items(items)
    shown = matching_items(items, words)
    for item in shown[:MOST_LINES]:
        print(f"{item.number} {item.role}: {item.name}")
    left_out = len(shown) - MOST_LINES
    if left_out > 0:
        print(f"... and {left_out} more; add words to narrow it")


def type_into(item: PageItem, text: str) -> None:
    if item.role == PASSWORD_ROLE:
        raise BrowserError(PASSWORD_REFUSAL)
    if not browser_of_this_system().focus(item):
        raise BrowserError(NOT_IN_FRONT_MESSAGE)
    ScreenControl(desktop_of_this_system()).type_text(text, into_terminal=False)


def items_file() -> Path:
    return picture_folder() / ITEMS_FILE_NAME


def save_items(items: list[PageItem]) -> None:
    """Save the items for the numbers of the next action, readable only by the owner."""
    path = items_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE_MODE)
    os.fchmod(descriptor, PRIVATE_FILE_MODE)
    with os.fdopen(descriptor, "w") as file:
        json.dump([asdict(item) for item in items], file)


def saved_item(number: int) -> PageItem:
    path = items_file()
    if not path.exists():
        raise BrowserError("There is no list yet. Run jarvia browser tabs or read first.")
    for saved in json.loads(path.read_text()):
        if saved["number"] == number:
            return PageItem(**{**saved, "path": tuple(saved["path"])})
    raise BrowserError(f"There is no item {number}. Read the page again.")

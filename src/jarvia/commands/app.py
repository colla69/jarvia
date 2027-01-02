"""`jarvia app`: the helper session reads and uses the programs of the desktop by name.

`read` saves what it lists in `screen/app-items.json` of the helper folder, apart from the items
of the browser. The numbers of `press` and `type` refer to that file.
"""

import argparse
import sys

from jarvia.app_control import (
    AppError,
    AppItem,
    Program,
    apps_of_this_system,
    matching_programs,
)
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._named_items import ItemError, SavedItems, focus_field, print_items
from jarvia.helper import HelperError
from jarvia.screen_control import ScreenControl, ScreenError, desktop_of_this_system
from jarvia.screen_stop import refuse_when_stopped

EXIT_APP_ERROR = 1
NOT_IN_FRONT_MESSAGE = "The program is not in front. Click the field on the screen first."
TERMINAL_REFUSAL = "Use jarvia screen type --terminal for a terminal."
NO_PRESS_MARK = " (no press)"
SAVED_ITEMS = SavedItems("app-items.json", AppItem, "jarvia app read", "Read the window again.")


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("app", help="read and use the programs of the desktop by name")
    actions = parser.add_subparsers(dest="action", title="actions")
    actions.add_parser("list", help="list the programs that can be read, with their windows")
    reading = actions.add_parser("read", help="list the items that show in a program")
    reading.add_argument("program", help="a part of the name of the program or of a window title")
    reading.add_argument("words", nargs="*", help="only the items whose name holds these words")
    pressing = actions.add_parser("press", help="press an item by its number")
    pressing.add_argument("number", type=int, help="a number that `read` printed")
    typing = actions.add_parser("type", help="write a text into a field")
    typing.add_argument("number", type=int, help="a number that `read` printed")
    typing.add_argument("text", nargs="+", help="the text")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one action in a program. After `jarvia screen stop`, every action is refused."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    try:
        refuse_when_stopped()
        if arguments.action == "list":
            print_programs(apps_of_this_system().programs())
        elif arguments.action == "read":
            read_program(arguments.program, arguments.words)
        elif arguments.action == "press":
            press(SAVED_ITEMS.item(arguments.number))
        else:
            type_into(SAVED_ITEMS.item(arguments.number), " ".join(arguments.text))
    except (AppError, ItemError, ScreenError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_APP_ERROR
    return EXIT_OK


def print_programs(programs: list[Program]) -> None:
    for program in programs:
        print(program_line(program))


def program_line(program: Program) -> str:
    return f"{program.name}: {', '.join(program.window_titles)}"


def read_program(wanted: str, words: list[str]) -> None:
    apps = apps_of_this_system()
    found = matching_programs(apps.programs(), wanted)
    if not found:
        raise AppError(f"I cannot read a program with the name {wanted}. Use the screen.")
    if len(found) > 1:
        lines = "\n".join(program_line(program) for program in found)
        raise AppError(f"{wanted} fits several programs. Name one of them:\n{lines}")
    items = apps.items(found[0])
    SAVED_ITEMS.save(items)
    print_items(items, words, item_line)


def item_line(item: AppItem) -> str:
    mark = "" if item.can_press else NO_PRESS_MARK
    return f"{item.number} {item.role}: {item.name}{mark}"


def press(item: AppItem) -> None:
    if not item.can_press:
        raise AppError(f"Item {item.number} cannot be pressed. Use the screen for it.")
    print(apps_of_this_system().press(item))


def type_into(item: AppItem, text: str) -> None:
    if item.is_in_terminal:
        raise AppError(TERMINAL_REFUSAL)
    focus_field(item, apps_of_this_system().focus, NOT_IN_FRONT_MESSAGE)
    ScreenControl(desktop_of_this_system()).type_text(text, into_terminal=False)

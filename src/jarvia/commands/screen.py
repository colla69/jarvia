"""`jarvia screen`: the helper session looks at the screen and uses the pointer and the keyboard."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.helper import HelperError, helper_folder
from jarvia.screen_control import (
    PICTURE_WIDTH,
    PicturePoint,
    PointerButton,
    ScreenControl,
    ScreenError,
    desktop_of_this_system,
)

EXIT_SCREEN_ERROR = 1
PICTURE_FOLDER_NAME = "screen"
# While this file is in the picture folder, the owner has stopped the screen work.
STOP_FILE_NAME = "stopped"
STOPPED_MESSAGE = (
    "The owner stopped the screen work. Do no more screen actions for this request, "
    "and say that you stopped."
)

# What each clicking action does: the button, and how many times.
_CLICKS = {
    "click": (PointerButton.LEFT, 1),
    "double-click": (PointerButton.LEFT, 2),
    "right-click": (PointerButton.RIGHT, 1),
    "middle-click": (PointerButton.MIDDLE, 1),
}


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "screen", help="look at the screen, or use the pointer and the keyboard on it"
    )
    actions = parser.add_subparsers(dest="action", title="actions")
    looking = actions.add_parser("look", help="save a picture of each screen and print its file")
    looking.add_argument(
        "screen", nargs="?", type=int, help="the number of one screen, 1 is the leftmost"
    )
    for action, (button, times) in _CLICKS.items():
        clicking = actions.add_parser(
            action, help=f"press the {button.value} button at a point, {times} time(s)"
        )
        _add_point(clicking)
    scrolling = actions.add_parser("scroll", help="turn the wheel at a point")
    _add_point(scrolling)
    scrolling.add_argument("notches", type=int, help="how far down; a negative number scrolls up")
    pressing = actions.add_parser("key", help="press one key, or several together")
    pressing.add_argument("keys", help="such as enter, f5 or ctrl+shift+t")
    # The guard looks for the full word --terminal, so argparse must not accept a shorter one.
    typing = actions.add_parser(
        "type", help="put a text where the keyboard writes", allow_abbrev=False
    )
    typing.add_argument(
        "--terminal", action="store_true", help="the text goes into a terminal window"
    )
    typing.add_argument("text", nargs="+", help="the text")
    actions.add_parser("stop", help="refuse every screen action until the next `start`")
    actions.add_parser("start", help="begin the screen work for a new request of the owner")


def _add_point(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("screen", type=int, help="the number of the screen, 1 is the leftmost")
    parser.add_argument("x", type=int, help=f"from the left of the picture, 0 to {PICTURE_WIDTH}")
    parser.add_argument("y", type=int, help="from the top of the picture")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one screen action. Only `look` prints something on success.

    After `stop`, every action is refused until `start`.
    """
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    try:
        stop_file = helper_folder() / PICTURE_FOLDER_NAME / STOP_FILE_NAME
        if arguments.action == "stop":
            stop_file.parent.mkdir(parents=True, exist_ok=True)
            stop_file.touch()
            return EXIT_OK
        if arguments.action == "start":
            stop_file.unlink(missing_ok=True)
            return EXIT_OK
        if stop_file.exists():
            raise ScreenError(STOPPED_MESSAGE)
        control = ScreenControl(desktop_of_this_system())
        if arguments.action == "look":
            for look in control.look(helper_folder() / PICTURE_FOLDER_NAME, arguments.screen):
                print(
                    f"screen {look.screen_number}: {look.picture_file} "
                    f"({PICTURE_WIDTH} x {look.picture_height})"
                )
        elif arguments.action in _CLICKS:
            button, times = _CLICKS[arguments.action]
            control.click(arguments.screen, _point(arguments), button, times)
        elif arguments.action == "scroll":
            control.scroll(arguments.screen, _point(arguments), arguments.notches)
        elif arguments.action == "key":
            control.press(arguments.keys)
        else:
            control.type_text(" ".join(arguments.text), into_terminal=arguments.terminal)
    except (ScreenError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_SCREEN_ERROR
    return EXIT_OK


def _point(arguments: argparse.Namespace) -> PicturePoint:
    return PicturePoint(arguments.x, arguments.y)

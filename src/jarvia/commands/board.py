"""`jarvia board`: the helper session records on the board what each session does."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.helper import HelperError, helper_folder
from jarvia.session_board import (
    BOARD_FOLDER_NAME,
    Card,
    CardState,
    cards,
    mark_seen,
    remove_card,
    set_card,
)

EXIT_BOARD_ERROR = 1
_STATE_NAMES = [state.value for state in CardState]


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("board", help="record what each session does, or list it")
    # The board actions take no --config, for the same reason as `jarvia session`: the helper
    # may write files in its own folder, so it could choose the config.
    actions = parser.add_subparsers(dest="action", title="actions")
    setting = actions.add_parser("set", help="give the session with this name a state")
    setting.add_argument("name", help="the name of the session, in quotes if it has spaces")
    # Checked in `run` and not with `choices`, so a wrong state gives one line and exit code 1.
    setting.add_argument("state", help=f"what the session does: {', '.join(_STATE_NAMES)}")
    setting.add_argument("text", nargs="*", help="the question or the result in one sentence")
    seeing = actions.add_parser(
        "seen",
        help="keep these sessions and those of this machine on the board, and remove the others",
    )
    seeing.add_argument("names", nargs="*", help="the names of all sessions that exist")
    removing = actions.add_parser("remove", help="take the session with this name off the board")
    removing.add_argument("name", help="the name of the session, in quotes if it has spaces")
    actions.add_parser("list", help="print one line for each session on the board")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one board action. Only `list` prints something on success."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    if arguments.action == "set" and arguments.state not in _STATE_NAMES:
        print(
            f'Unknown state "{arguments.state}", use one of: {", ".join(_STATE_NAMES)}',
            file=sys.stderr,
        )
        return EXIT_BOARD_ERROR

    try:
        folder = helper_folder() / BOARD_FOLDER_NAME
        if arguments.action == "set":
            set_card(folder, arguments.name, CardState(arguments.state), " ".join(arguments.text))
        elif arguments.action == "seen":
            mark_seen(folder, arguments.names)
        elif arguments.action == "remove":
            remove_card(folder, arguments.name)
        else:
            for card in cards(folder):
                print(_card_line(card))
    except (HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_BOARD_ERROR
    return EXIT_OK


def _card_line(card: Card) -> str:
    line = f"{card.session_name}: {card.state.value}"
    if card.text:
        line += f" - {card.text}"
    return line

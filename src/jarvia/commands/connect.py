"""`jarvia connect`: the helper session connects the owner to one session, or goes back."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.connection_wish import wish_back, wish_connection
from jarvia.helper import HelperError, helper_folder
from jarvia.session_board import BOARD_FOLDER_NAME, cards
from jarvia.sessions import same_name

EXIT_CONNECT_ERROR = 1
BACK_WORD = "back"


def register(subcommands: argparse._SubParsersAction) -> None:
    # No --config, for the same reason as `jarvia board`: the helper may write files in its own
    # folder, so it could choose the config.
    parser = subcommands.add_parser(
        "connect", help="connect the owner to the session with this name, or go back with 'back'"
    )
    parser.add_argument(
        "name", nargs="+", help=f"the name of a session on the board, or '{BACK_WORD}'"
    )


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Write the wish for the running Jarvia. Print a line only when the name fits no card."""
    name = " ".join(arguments.name)
    try:
        folder = helper_folder()
        if name == BACK_WORD:
            wish_back(folder)
            return EXIT_OK
        session_names = [card.session_name for card in cards(folder / BOARD_FOLDER_NAME)]
        matches = [session_name for session_name in session_names if same_name(session_name, name)]
        if len(matches) == 1:
            wish_connection(folder, matches[0])
            return EXIT_OK
    except (HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_CONNECT_ERROR
    print(_no_single_match_line(name, matches, session_names))
    return EXIT_CONNECT_ERROR


def _no_single_match_line(name: str, matches: list[str], session_names: list[str]) -> str:
    if matches:
        return f'Several sessions fit "{name}": {", ".join(matches)}.'
    if not session_names:
        return "There is no session on the board."
    return f'No session is called "{name}". The sessions are: {", ".join(session_names)}.'

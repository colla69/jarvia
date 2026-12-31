"""`jarvia wait`: the helper session starts and ends a wait for the reply of another session."""

import argparse
import sys
import time

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.commands._start import load_settings
from jarvia.config import ConfigError
from jarvia.helper import HelperError, helper_folder
from jarvia.waits import WAITS_FOLDER_NAME, end_wait, open_waits, start_wait, waiting_line

EXIT_WAIT_ERROR = 1


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "wait", help="start, end or list a wait for the reply of another session"
    )
    actions = parser.add_subparsers(dest="action", title="actions")
    for action, help_text in [
        ("start", "start waiting for the reply of the session with this name"),
        ("end", "stop waiting for the session with this name"),
    ]:
        action_parser = actions.add_parser(action, help=help_text)
        action_parser.add_argument("name", nargs="+", help="the name of the session")
        add_config_option(action_parser)
    listing = actions.add_parser("list", help="name the sessions that Jarvia waits for")
    add_config_option(listing)


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one wait action and print the line for the brain to say."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK

    try:
        load_settings(arguments.config)
        folder = helper_folder() / WAITS_FOLDER_NAME
        if arguments.action == "start":
            name = " ".join(arguments.name)
            start_wait(folder, name)
            lines = [f"Waiting for {name}."]
        elif arguments.action == "end":
            name = " ".join(arguments.name)
            end_wait(folder, name)
            lines = [f"No longer waiting for {name}."]
        else:
            now = time.time()
            lines = [waiting_line(wait, now) for wait in open_waits(folder)]
            lines = lines or ["Jarvia waits for no session."]
    except (ConfigError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_WAIT_ERROR
    print("\n".join(lines))
    return EXIT_OK

"""`jarvia session`: opens, lists and stops Claude Code sessions with Remote Control."""

import argparse
import sys

from jarvia.claude_brain import BrainChoice
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._start import load_settings
from jarvia.config import ConfigError
from jarvia.helper import HelperError, helper_folder
from jarvia.sessions import (
    SESSION_EFFORT_LEVELS,
    SessionAlreadyRunning,
    SessionError,
    open_session,
    running_sessions,
    stop_session,
)
from jarvia.settings.brain import BrainConfig

EXIT_SESSION_ERROR = 1


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "session", help="open, list or stop a Claude Code session with Remote Control"
    )
    # The session actions take no --config. The helper may write files in its own folder,
    # so a config that it chose could name any program as the command, or a pid file that
    # points at any process.
    actions = parser.add_subparsers(dest="action", title="actions")
    for action, help_text in [
        ("open", "open a session in the project with this name"),
        ("stop", "stop the session in the project with this name"),
    ]:
        action_parser = actions.add_parser(action, help=help_text)
        action_parser.add_argument("name", nargs="+", help="the name of the project")
        if action == "open":
            action_parser.add_argument(
                "--model", default="", help="the model, such as sonnet; empty for the default"
            )
            action_parser.add_argument(
                "--effort",
                default="",
                help=f"how hard it thinks: {', '.join(SESSION_EFFORT_LEVELS)}",
            )
    listing = actions.add_parser("list", help="name the sessions that Jarvia started")
    listing.set_defaults(name=[])


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one session action and print the line for the brain to say."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK

    name = " ".join(arguments.name)
    try:
        command = load_settings().section(BrainConfig).command
        folder = helper_folder()
        if arguments.action == "open":
            choice = BrainChoice(arguments.model, arguments.effort)
            opened = open_session(name, folder, command, choice)
            line = _opened_line(opened, choice)
        elif arguments.action == "stop":
            line = f"Stopped the session in {stop_session(name, folder)}."
        else:
            line = _running_sessions_line(running_sessions(folder))
    except SessionAlreadyRunning as error:
        line = f"A session in {error} is already running."
    except (ConfigError, HelperError, SessionError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_SESSION_ERROR
    print(line)
    return EXIT_OK


def _opened_line(session_name: str, choice: BrainChoice) -> str:
    if choice == BrainChoice():
        return f"Opened a session in {session_name}."
    return f"Opened a session in {session_name}, on {choice.spoken()}."


def _running_sessions_line(names: list[str]) -> str:
    if not names:
        return "No session that I started is running."
    return f"Running sessions that I started: {', '.join(names)}."

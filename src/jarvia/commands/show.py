"""`jarvia show`: brings the window of the running Jarvia to the front."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies

EXIT_NOT_RUNNING = 1

NOT_RUNNING_LINE = "Jarvia is not running. Start it with: jarvia run"


def register(subcommands: argparse._SubParsersAction) -> None:
    subcommands.add_parser("show", help="bring the window of the running Jarvia to the front")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    # Qt loads only here, so the other commands work on a machine where Qt cannot load.
    from jarvia.desk.app import show_running_jarvia

    if show_running_jarvia():
        return EXIT_OK
    print(NOT_RUNNING_LINE, file=sys.stderr)
    return EXIT_NOT_RUNNING

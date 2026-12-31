"""`jarvia service`: starts Jarvia at each login, or stops that."""

import argparse
import sys

from jarvia.autostart import AutostartError, AutostartStatus, system_autostart
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.helper import HelperError, helper_folder

EXIT_SERVICE_ERROR = 1


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("service", help="start Jarvia when you log in, or stop that")
    actions = parser.add_subparsers(dest="action", title="actions")
    actions.add_parser("install", help="start Jarvia now and at each login")
    actions.add_parser("uninstall", help="stop Jarvia and no longer start it at login")
    actions.add_parser("status", help="say whether Jarvia starts at login and runs")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK

    try:
        autostart = system_autostart()
        if arguments.action == "install":
            # A service with a wrong JARVIA_HOME would fail at each login.
            helper_folder()
            autostart.install()
            line = "Jarvia now starts when you log in."
        elif arguments.action == "uninstall":
            autostart.uninstall()
            line = "Jarvia no longer starts by itself."
        else:
            line = _status_line(autostart.status())
    except (AutostartError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_SERVICE_ERROR
    print(line)
    return EXIT_OK


def _status_line(status: AutostartStatus) -> str:
    starts = "starts" if status.is_installed else "does not start"
    runs = "is running" if status.is_running else "is not running"
    joining_word = "and" if status.is_installed == status.is_running else "but"
    return f"Jarvia {starts} when you log in, {joining_word} the service {runs}."

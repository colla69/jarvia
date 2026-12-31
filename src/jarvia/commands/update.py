"""`jarvia update`: sets up the installed copy of Jarvia, and brings it up to date."""

import argparse
import sys

from jarvia.autostart import AutostartError, system_autostart
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._start import load_settings
from jarvia.config import ConfigError
from jarvia.helper import HelperError
from jarvia.settings.update import UpdateConfig
from jarvia.update import UpdateError
from jarvia.update.builder import MOST_SUBJECT_LINES, Builder, run_command
from jarvia.update.layout import Layout, installed_layout, linked_version
from jarvia.update.switch import switch_to, write_launcher
from jarvia.voice.engine_build import wheels_folder

EXIT_UPDATE_ERROR = 1

NOT_INSTALLED_LINE = (
    "This Jarvia runs from a working folder. "
    "Set up the self-updating copy with: jarvia update install"
)
UP_TO_DATE_LINE = "Already up to date."


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("update", help="set up or update the installed copy of Jarvia")
    actions = parser.add_subparsers(dest="action", title="actions")
    actions.add_parser("install", help="install the newest version, separate from any other folder")
    actions.add_parser("now", help="get the newest version and switch to it")
    actions.add_parser("status", help="say which version is installed and which one is newest")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK

    try:
        layout = installed_layout()
        if arguments.action == "install":
            _install(layout)
        elif not layout.is_installed():
            raise UpdateError(NOT_INSTALLED_LINE)
        elif arguments.action == "now":
            _update(layout)
        else:
            print(_status_line(layout))
    except (UpdateError, AutostartError, ConfigError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_UPDATE_ERROR
    return EXIT_OK


def _install(layout: Layout) -> None:
    builder = _builder(layout)
    with layout.locked():
        name = builder.build_newest()
        switch_to(layout, name)
        write_launcher(layout)
    # Flushed, because the restart below can end this command when Jarvia itself runs it.
    print(f"Installed Jarvia {name} in {layout.data_folder}.", flush=True)

    autostart = system_autostart()
    if autostart.status().is_installed:
        autostart.install()
        print("The service at login now starts this copy, and I restarted it.")
    else:
        print("To start it at each login, run: jarvia service install")


def _update(layout: Layout) -> None:
    builder = _builder(layout)
    with layout.locked():
        old_name = linked_version(layout.current)
        new_name = builder.build_newest()
        if new_name == old_name:
            print(UP_TO_DATE_LINE)
            return
        switch_to(layout, new_name)
        subject_lines = builder.new_subject_lines(old_name, new_name)[:MOST_SUBJECT_LINES]
    news = f": {'; '.join(subject_lines)}" if subject_lines else ""
    print(f"Updated to {new_name}{news}.", flush=True)

    autostart = system_autostart()
    if autostart.status().is_running:
        autostart.restart()


def _builder(layout: Layout) -> Builder:
    # This also creates a missing helper folder. If `install/` came first, the folder would
    # exist, and Jarvia would never write its template there.
    settings = load_settings().section(UpdateConfig)
    return Builder(layout, settings.repository, settings.branch, wheels_folder(), run_command)


def _status_line(layout: Layout) -> str:
    running = f"Jarvia runs version {linked_version(layout.current)}."
    newest = layout.newest_version()
    if newest is None:
        return f"{running} I never checked for a newer one."
    checked_at = f"{newest.checked_at:%Y-%m-%d %H:%M}"
    return f"{running} The newest one I know is {newest.name}, checked on {checked_at}."

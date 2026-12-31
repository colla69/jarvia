"""`jarvia run`: the conversation in the background, with a tray icon and a text window."""

import argparse
import sys
from typing import Protocol

from jarvia.commands import EXIT_OK
from jarvia.commands._conversation import StartFailed, converse, ready_config
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.config import default_config_path
from jarvia.ports import Listener, Speaker
from jarvia.settings.brain import BrainConfig
from jarvia.settings.character import CharacterConfig

ALREADY_RUNNING_LINE = "Jarvia is already running."


class DeskWindow(Listener, Speaker, Protocol):
    """The window of `jarvia run`, as the conversation sees it."""

    def report_brain_failure(self) -> None: ...


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "run", help="run in the background, with a tray icon and a text window"
    )
    add_config_option(parser)


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    # Qt loads only here, so `chat` still works on a machine where Qt cannot load.
    from jarvia.desk.app import run_desk, show_running_jarvia, show_start_error

    if show_running_jarvia():
        print(ALREADY_RUNNING_LINE)
        return EXIT_OK

    try:
        config = ready_config(arguments.config or default_config_path())
    except StartFailed as failure:
        print(failure.message, end="", file=sys.stderr)
        show_start_error(failure.message)
        return failure.exit_code

    def converse_in(window: DeskWindow) -> None:
        converse(
            config,
            dependencies.create_brain,
            window,
            window,
            on_brain_failure=window.report_brain_failure,
        )

    return run_desk(
        config.section(CharacterConfig).name, config.section(BrainConfig).folder, converse_in
    )

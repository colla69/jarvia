"""`jarvia chat`: the conversation in a terminal."""

import argparse
import contextlib
import sys

from jarvia.chat_screen import ChatScreen
from jarvia.commands import EXIT_OK
from jarvia.commands._conversation import (
    StartFailed,
    converse,
    current_waiting_lines,
    ready_start,
)
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.ports import Listener, Speaker
from jarvia.settings.character import CharacterConfig
from jarvia.text_io import LineListener, PrintSpeaker


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("chat", help="type questions and read the answers")
    add_config_option(parser)


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    try:
        start = ready_start(arguments.config)
    except StartFailed as failure:
        print(failure.message, end="", file=sys.stderr)
        return failure.exit_code
    config = start.config
    if start.old_settings_note is not None:
        print(start.old_settings_note, file=sys.stderr)

    listener, speaker = _listener_and_speaker(config.section(CharacterConfig).name)
    # Ctrl+C is a normal way to end the chat, so it is not an error.
    with contextlib.suppress(KeyboardInterrupt):
        converse(
            config, dependencies.create_brain, listener, speaker, config_path=start.config_path
        )
    return EXIT_OK


def _listener_and_speaker(name: str) -> tuple[Listener, Speaker]:
    """The chat screen in a terminal. Plain lines when the input or the output is piped."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        screen = ChatScreen(name, waiting_lines=current_waiting_lines)
        return screen, screen
    return LineListener(sys.stdin), PrintSpeaker()

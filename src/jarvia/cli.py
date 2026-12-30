"""The `jarvia` command."""

import argparse
import contextlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from jarvia import __version__
from jarvia.character import character_prompt
from jarvia.claude_brain import ClaudeBrain
from jarvia.config import EXAMPLE_CONFIG, Config, ConfigError, default_config_path, load_config
from jarvia.conversation import run_conversation
from jarvia.ports import Brain
from jarvia.text_io import LineListener, PrintSpeaker

EXIT_OK = 0
EXIT_CONFIG_ERROR = 2


class ClosableBrain(Brain, Protocol):
    def close(self) -> None: ...


BrainFactory = Callable[[Config], ClosableBrain]


def create_claude_brain(config: Config) -> ClaudeBrain:
    return ClaudeBrain(
        config.brain.folder,
        config.brain.command,
        config.brain.extra_args,
        system_prompt=character_prompt(config.character.name, config.character.address),
    )


def main(argv: list[str] | None = None, create_brain: BrainFactory = create_claude_brain) -> int:
    parser = _argument_parser()
    arguments = parser.parse_args(argv)
    if arguments.subcommand == "chat":
        return _chat(arguments.config or default_config_path(), create_brain)
    parser.print_help()
    return EXIT_OK


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvia",
        description="A voice in front of your Claude Code sessions.",
    )
    parser.add_argument("--version", action="version", version=f"jarvia {__version__}")
    subcommands = parser.add_subparsers(dest="subcommand", title="commands")
    chat = subcommands.add_parser("chat", help="type questions and read the answers")
    chat.add_argument(
        "--config",
        type=Path,
        metavar="PATH",
        help="the config file to use instead of the default one",
    )
    return parser


def _chat(config_path: Path, create_brain: BrainFactory) -> int:
    try:
        config = load_config(config_path)
    except ConfigError as error:
        print(error, file=sys.stderr)
        print(f"Write your settings to {config_path}, for example:", file=sys.stderr)
        print(EXAMPLE_CONFIG, end="", file=sys.stderr)
        return EXIT_CONFIG_ERROR

    # Ctrl+C is a normal way to end the chat, so it is not an error.
    with (
        contextlib.suppress(KeyboardInterrupt),
        contextlib.closing(create_brain(config)) as brain,
    ):
        run_conversation(
            LineListener(sys.stdin),
            brain,
            PrintSpeaker(),
            acknowledge_after=config.conversation.acknowledge_after_seconds,
            acknowledgement=f"One moment, {config.character.address}.",
        )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())

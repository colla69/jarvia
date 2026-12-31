"""The `jarvia` command."""

import argparse
import contextlib
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Protocol

from jarvia import __version__
from jarvia.abilities import plugin_folder
from jarvia.announcer import Announcer
from jarvia.character import character_prompt
from jarvia.claude_brain import ClaudeBrain
from jarvia.config import EXAMPLE_CONFIG, Config, ConfigError, default_config_path, load_config
from jarvia.conversation import run_conversation
from jarvia.guard import settings_with_guard
from jarvia.helper import HelperError, ensure_helper_folder
from jarvia.ports import Brain, NoticeSource, Speaker
from jarvia.text_io import LineListener, PrintSpeaker

EXIT_OK = 0
EXIT_CONFIG_ERROR = 2
EXIT_HELPER_ERROR = 2


class ClosableBrain(Brain, Protocol):
    def close(self) -> None: ...


BrainFactory = Callable[[Config], ClosableBrain]


def create_claude_brain(config: Config) -> ClaudeBrain:
    return ClaudeBrain(
        config.brain.folder,
        config.brain.command,
        (
            "--settings",
            settings_with_guard(config.brain.folder),
            "--plugin-dir",
            str(plugin_folder()),
            *config.brain.extra_args,
        ),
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

    try:
        folder_is_new = ensure_helper_folder(config.brain.folder)
    except HelperError as error:
        print(error, file=sys.stderr)
        return EXIT_HELPER_ERROR
    if folder_is_new:
        print(f"Created the helper folder {config.brain.folder}.", file=sys.stderr)

    speaker = PrintSpeaker()
    speaking = threading.Lock()
    # Ctrl+C is a normal way to end the chat, so it is not an error.
    with (
        contextlib.suppress(KeyboardInterrupt),
        contextlib.closing(create_brain(config)) as brain,
        _announcing_notices_of(brain, speaker, speaking),
    ):
        run_conversation(
            LineListener(sys.stdin),
            brain,
            speaker,
            acknowledge_after=config.conversation.acknowledge_after_seconds,
            acknowledgement=f"One moment, {config.character.address}.",
            speaking=speaking,
        )
    return EXIT_OK


@contextlib.contextmanager
def _announcing_notices_of(
    brain: Brain, speaker: Speaker, speaking: threading.Lock
) -> Iterator[None]:
    """Speak the brain's notices during the `with` block, if it is a brain that has any."""
    if not isinstance(brain, NoticeSource):
        yield
        return
    announcer = Announcer(brain, speaker, speaking)
    announcer.start()
    try:
        yield
    finally:
        announcer.stop()


if __name__ == "__main__":
    raise SystemExit(main())

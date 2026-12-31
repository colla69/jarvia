"""The `jarvia` command. Each subcommand has a module of its own in `jarvia.commands`."""

import argparse
from collections.abc import Iterable
from types import ModuleType

from jarvia import __version__, commands
from jarvia.commands import EXIT_OK
from jarvia.commands._conversation import create_claude_brain
from jarvia.commands._dependencies import BrainFactory, Dependencies
from jarvia.discovery import public_modules


def main(argv: list[str] | None = None, create_brain: BrainFactory = create_claude_brain) -> int:
    command_modules = public_modules(commands, required_names=("register", "run"))
    parser = _argument_parser(command_modules.values())
    arguments = parser.parse_args(argv)
    if arguments.subcommand is None:
        parser.print_help()
        return EXIT_OK
    return command_modules[arguments.subcommand].run(arguments, Dependencies(create_brain))


def _argument_parser(command_modules: Iterable[ModuleType]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvia",
        description="A voice in front of your Claude Code sessions.",
    )
    parser.add_argument("--version", action="version", version=f"jarvia {__version__}")
    # A command with actions of its own shows this help when the owner names no action.
    parser.set_defaults(print_jarvia_help=parser.print_help)
    subcommands = parser.add_subparsers(dest="subcommand", title="commands")
    for module in command_modules:
        module.register(subcommands)
    return parser


if __name__ == "__main__":
    raise SystemExit(main())

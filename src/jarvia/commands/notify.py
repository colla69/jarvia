"""`jarvia notify`: makes the running chat say a text."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.config import ConfigError, default_config_path, load_config
from jarvia.notices import INBOX_FOLDER_NAME, write_notice
from jarvia.settings.brain import BrainConfig

EXIT_NOTIFY_ERROR = 1


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("notify", help="make the running chat say a text")
    parser.add_argument("text", nargs="+", help="what to say")
    add_config_option(parser)


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    try:
        config = load_config(arguments.config or default_config_path())
        folder = config.section(BrainConfig).folder
        if not folder.is_dir():
            print(f"There is no helper folder {folder}. Run `jarvia chat` first.", file=sys.stderr)
            return EXIT_NOTIFY_ERROR
        write_notice(folder / INBOX_FOLDER_NAME, " ".join(arguments.text))
    except (ConfigError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_NOTIFY_ERROR
    return EXIT_OK

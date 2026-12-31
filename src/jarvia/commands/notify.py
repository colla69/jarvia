"""`jarvia notify`: makes the running chat say a text."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.commands._start import load_settings
from jarvia.config import ConfigError
from jarvia.helper import HelperError, helper_folder
from jarvia.notices import INBOX_FOLDER_NAME, write_notice

EXIT_NOTIFY_ERROR = 1


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("notify", help="make the running chat say a text")
    parser.add_argument("text", nargs="+", help="what to say")
    add_config_option(parser)


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    try:
        load_settings(arguments.config)
        write_notice(helper_folder() / INBOX_FOLDER_NAME, " ".join(arguments.text))
    except (ConfigError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_NOTIFY_ERROR
    return EXIT_OK

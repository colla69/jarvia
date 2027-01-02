"""`jarvia settings`: shows the settings and changes one of them."""

import argparse
import sys

from jarvia.brain_settings import EFFORT_KEY, MODEL_KEY
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.config import ConfigError, default_config_path
from jarvia.helper import HelperError
from jarvia.settings_file import change_setting, current_setting, current_settings, toml_text

EXIT_SETTINGS_ERROR = 1
# The running brain follows these two in the settings file, so they need no restart.
KEYS_FOLLOWED_WHILE_RUNNING = frozenset({MODEL_KEY, EFFORT_KEY})


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("settings", help="show the settings or change one of them")
    # Like the session actions, these take no --config: `set` changes only the owner's own file.
    actions = parser.add_subparsers(dest="action", title="actions")
    getting = actions.add_parser("get", help="print the value of one setting")
    setting = actions.add_parser("set", help="change one setting in the config file")
    for action_parser in (getting, setting):
        action_parser.add_argument(
            "key", metavar="section.key", help="the setting, such as character.address"
        )
    setting.add_argument("value", help="the new value: a TOML value, or a text without quotes")
    actions.add_parser("list", help="print every setting with its value")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one settings action and print the lines for the brain."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK

    try:
        path = default_config_path()
        if arguments.action == "list":
            lines = [f"{key} = {toml_text(value)}" for key, value in current_settings(path).items()]
        elif arguments.action == "get":
            lines = [_spoken(current_setting(path, arguments.key))]
        else:
            change_setting(path, arguments.key, arguments.value)
            new_value = _spoken(current_setting(path, arguments.key))
            lines = [f"{arguments.key} is now {new_value}. {_when_it_takes_effect(arguments.key)}"]
    except (ConfigError, HelperError) as error:
        print(error, file=sys.stderr)
        return EXIT_SETTINGS_ERROR
    print("\n".join(lines))
    return EXIT_OK


def _when_it_takes_effect(key: str) -> str:
    if key in KEYS_FOLLOWED_WHILE_RUNNING:
        return "It takes effect before the next question."
    return "It takes effect when I restart."


def _spoken(value: object) -> str:
    return value if isinstance(value, str) else toml_text(value)

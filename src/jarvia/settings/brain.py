"""The `[brain]` section: the `claude` command and the folder it runs in."""

import os
from dataclasses import dataclass
from pathlib import Path

from jarvia.helper import DEFAULT_HELPER_FOLDER
from jarvia.settings._checks import ConfigError, reject_unknown_keys

SECTION = "brain"

EXAMPLE = f"""\
[brain]
folder = "{DEFAULT_HELPER_FOLDER}"  # optional
command = "claude"           # optional
extra_args = []              # optional
"""


@dataclass(frozen=True)
class BrainConfig:
    folder: Path
    command: str
    extra_args: tuple[str, ...]


def from_table(table: dict) -> BrainConfig:
    reject_unknown_keys(table, known_keys={"folder", "command", "extra_args"}, prefix="brain.")

    command = table.get("command", "claude")
    if not isinstance(command, str):
        raise ConfigError("brain.command must be a text in quotes")
    extra_args = table.get("extra_args", [])
    if not isinstance(extra_args, list) or not all(isinstance(arg, str) for arg in extra_args):
        raise ConfigError("brain.extra_args must be a list of texts in quotes")
    folder = _absolute_folder(table.get("folder", DEFAULT_HELPER_FOLDER))
    return BrainConfig(folder, command, tuple(extra_args))


def _absolute_folder(folder_setting: object) -> Path:
    if not isinstance(folder_setting, str):
        raise ConfigError("brain.folder must be a text in quotes")
    # os.path.expanduser never raises for an unknown "~user", but Path.expanduser does.
    folder = os.path.expanduser(folder_setting)
    # A relative or empty path would start Claude Code wherever the owner runs `jarvia`.
    if not os.path.isabs(folder):
        raise ConfigError(f'brain.folder must start with "/" or "~/": "{folder}"')
    return Path(folder)

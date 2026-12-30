"""Reads the owner's settings from a TOML file."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

EXAMPLE_CONFIG = """\
[brain]
folder = "~/path/to/helper-project"
command = "claude"
extra_args = []
"""


class ConfigError(Exception):
    """The config file cannot be used. The message names the file and the problem."""


@dataclass(frozen=True)
class BrainConfig:
    folder: Path
    command: str
    extra_args: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    brain: BrainConfig


def default_config_path() -> Path:
    settings_folder = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(settings_folder) / "jarvia" / "config.toml"


def load_config(path: Path) -> Config:
    try:
        sections = _read_toml(path)
        _reject_unknown_keys(sections, known_keys={"brain"}, prefix="")
        return Config(brain=_brain_config(sections.get("brain", {})))
    except ConfigError as error:
        raise ConfigError(f"{path}: {error}") from error


def _read_toml(path: Path) -> dict:
    try:
        with path.open("rb") as config_file:
            return tomllib.load(config_file)
    except FileNotFoundError as error:
        raise ConfigError("the file does not exist") from error
    except OSError as error:
        raise ConfigError(f"the file cannot be read: {error.strerror}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"the file is not valid TOML: {error}") from error


def _brain_config(section: object) -> BrainConfig:
    if not isinstance(section, dict):
        raise ConfigError("brain must be a section, written as [brain]")
    _reject_unknown_keys(section, known_keys={"folder", "command", "extra_args"}, prefix="brain.")
    if "folder" not in section:
        raise ConfigError("brain.folder is missing")

    command = section.get("command", "claude")
    if not isinstance(command, str):
        raise ConfigError("brain.command must be a text in quotes")
    extra_args = section.get("extra_args", [])
    if not isinstance(extra_args, list) or not all(isinstance(arg, str) for arg in extra_args):
        raise ConfigError("brain.extra_args must be a list of texts in quotes")
    return BrainConfig(_existing_folder(section["folder"]), command, tuple(extra_args))


def _existing_folder(folder_setting: object) -> Path:
    if not isinstance(folder_setting, str):
        raise ConfigError("brain.folder must be a text in quotes")
    # The functions of os.path never raise here, but those of Path can: expanduser for an
    # unknown "~user", and is_dir for a folder without access before Python 3.14.
    folder = os.path.expanduser(folder_setting)
    # A relative or empty path would start Claude Code wherever the owner runs `jarvia`.
    if not os.path.isabs(folder):
        raise ConfigError(f'brain.folder must start with "/" or "~/": "{folder}"')
    if not os.path.isdir(folder):
        raise ConfigError(f"brain.folder is not an existing folder: {folder}")
    return Path(folder)


def _reject_unknown_keys(table: dict, known_keys: set[str], prefix: str) -> None:
    for key in table:
        if key not in known_keys:
            raise ConfigError(f"unknown key {prefix}{key}")

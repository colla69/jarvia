"""Reads the owner's settings from a TOML file.

Each section of the file has a module of its own in `jarvia.settings`.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from jarvia.helper import CONFIG_NAME, helper_folder
from jarvia.settings._checks import ConfigError, reject_unknown_keys
from jarvia.settings._example import settings_modules

# How `jarvia` ends when it cannot use the config. The service at login does not restart then.
EXIT_CONFIG_ERROR = 2


@dataclass(frozen=True)
class Config:
    sections: Mapping[type, object]

    def section[Section](self, section_type: type[Section]) -> Section:
        """The settings of one section, asked for by the dataclass of its settings module."""
        return self.sections[section_type]


def default_config_path() -> Path:
    """The settings file in the helper folder. Raise `HelperError` if `JARVIA_HOME` is wrong."""
    return helper_folder() / CONFIG_NAME


def old_settings_note(config_path: Path) -> str | None:
    """The sentence for an owner whose settings are still where an older Jarvia read them.

    `config_path` is the file that Jarvia reads now.
    """
    old_path = user_settings_folder() / "jarvia" / "config.toml"
    # A link or `--config` can make Jarvia read the old file on purpose.
    if not os.path.isfile(old_path) or os.path.realpath(old_path) == os.path.realpath(config_path):
        return None
    return (
        f"Your settings are still in {old_path}. Move them to {default_config_path()}; "
        "the old file is not read any more."
    )


def user_settings_folder() -> Path:
    """The folder that holds the settings of all programs of this user."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def load_config(path: Path) -> Config:
    try:
        tables = _read_toml(path)
        modules = settings_modules()
        reject_unknown_keys(tables, {module.SECTION for module in modules}, prefix="")
        sections = [_section(module, tables.get(module.SECTION, {})) for module in modules]
        return Config({type(section): section for section in sections})
    except ConfigError as error:
        raise ConfigError(f"{path}: {error}") from error


def _read_toml(path: Path) -> dict:
    try:
        with path.open("rb") as config_file:
            return tomllib.load(config_file)
    except FileNotFoundError:
        # Every setting has a default, so Jarvia also works on a machine without a config.
        return {}
    except OSError as error:
        raise ConfigError(f"the file cannot be read: {error.strerror}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"the file is not valid TOML: {error}") from error


def _section(module: ModuleType, table: object) -> object:
    if not isinstance(table, dict):
        raise ConfigError(f"{module.SECTION} must be a section, written as [{module.SECTION}]")
    return module.from_table(table)

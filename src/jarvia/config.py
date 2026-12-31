"""Reads the owner's settings from a TOML file.

Each section of the file has a module of its own in `jarvia.settings`.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from jarvia import settings
from jarvia.discovery import public_modules
from jarvia.settings._checks import ConfigError, reject_unknown_keys

# How `jarvia` ends when it cannot use the config. The service at login does not restart then.
EXIT_CONFIG_ERROR = 2


@dataclass(frozen=True)
class Config:
    sections: Mapping[type, object]

    def section[Section](self, section_type: type[Section]) -> Section:
        """The settings of one section, asked for by the dataclass of its settings module."""
        return self.sections[section_type]


def default_config_path() -> Path:
    return user_settings_folder() / "jarvia" / "config.toml"


def user_settings_folder() -> Path:
    """The folder that holds the settings of all programs of this user."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def load_config(path: Path) -> Config:
    try:
        tables = _read_toml(path)
        modules = _settings_modules()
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


def _settings_modules() -> list[ModuleType]:
    modules = public_modules(settings, required_names=("SECTION", "EXAMPLE", "from_table"))
    # The sort keeps the alphabetical order of all modules after the first one.
    return sorted(modules.values(), key=lambda module: module.SECTION != settings.FIRST_SECTION)


def _example_config() -> str:
    return "\n".join(module.EXAMPLE for module in _settings_modules() if module.EXAMPLE)


EXAMPLE_CONFIG = _example_config()

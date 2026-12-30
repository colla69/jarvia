"""Reads the owner's settings from a TOML file."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from jarvia.attention import DEFAULT_NAMES, DEFAULT_WINDOW_SECONDS
from jarvia.character import DEFAULT_ADDRESS, DEFAULT_NAME
from jarvia.patience import DEFAULT_ACKNOWLEDGE_AFTER_SECONDS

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
class CharacterConfig:
    name: str
    address: str


@dataclass(frozen=True)
class AttentionConfig:
    names: tuple[str, ...]
    window_seconds: float


@dataclass(frozen=True)
class ConversationConfig:
    acknowledge_after_seconds: float


@dataclass(frozen=True)
class Config:
    brain: BrainConfig
    character: CharacterConfig
    attention: AttentionConfig
    conversation: ConversationConfig


def default_config_path() -> Path:
    settings_folder = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(settings_folder) / "jarvia" / "config.toml"


def load_config(path: Path) -> Config:
    try:
        sections = _read_toml(path)
        _reject_unknown_keys(
            sections, known_keys={"brain", "character", "attention", "conversation"}, prefix=""
        )
        return Config(
            brain=_brain_config(sections.get("brain", {})),
            character=_character_config(sections.get("character", {})),
            attention=_attention_config(sections.get("attention", {})),
            conversation=_conversation_config(sections.get("conversation", {})),
        )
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


def _character_config(section: object) -> CharacterConfig:
    if not isinstance(section, dict):
        raise ConfigError("character must be a section, written as [character]")
    _reject_unknown_keys(section, known_keys={"name", "address"}, prefix="character.")
    return CharacterConfig(
        name=_non_empty_text(section.get("name", DEFAULT_NAME), key="character.name"),
        address=_non_empty_text(section.get("address", DEFAULT_ADDRESS), key="character.address"),
    )


def _non_empty_text(setting: object, key: str) -> str:
    if not isinstance(setting, str):
        raise ConfigError(f"{key} must be a text in quotes")
    if not setting.strip():
        raise ConfigError(f"{key} must not be empty")
    return setting


def _attention_config(section: object) -> AttentionConfig:
    if not isinstance(section, dict):
        raise ConfigError("attention must be a section, written as [attention]")
    _reject_unknown_keys(section, known_keys={"names", "window_seconds"}, prefix="attention.")
    return AttentionConfig(
        names=_attention_names(section.get("names", list(DEFAULT_NAMES))),
        window_seconds=_number_of_zero_or_more(
            section.get("window_seconds", DEFAULT_WINDOW_SECONDS), key="attention.window_seconds"
        ),
    )


def _attention_names(setting: object) -> tuple[str, ...]:
    if (
        not isinstance(setting, list)
        or not setting
        or not all(isinstance(name, str) and name.strip() for name in setting)
    ):
        raise ConfigError(
            "attention.names must be a list of one or more texts in quotes, none of them empty"
        )
    return tuple(setting)


def _conversation_config(section: object) -> ConversationConfig:
    if not isinstance(section, dict):
        raise ConfigError("conversation must be a section, written as [conversation]")
    _reject_unknown_keys(section, known_keys={"acknowledge_after_seconds"}, prefix="conversation.")
    return ConversationConfig(
        acknowledge_after_seconds=_number_of_zero_or_more(
            section.get("acknowledge_after_seconds", DEFAULT_ACKNOWLEDGE_AFTER_SECONDS),
            key="conversation.acknowledge_after_seconds",
        )
    )


def _number_of_zero_or_more(setting: object, key: str) -> float:
    # In Python, true and false count as numbers too. "Not >= 0" also refuses TOML's nan.
    is_number = isinstance(setting, int | float) and not isinstance(setting, bool)
    if not is_number or not setting >= 0:
        raise ConfigError(f"{key} must be a number of 0 or more")
    return setting


def _reject_unknown_keys(table: dict, known_keys: set[str], prefix: str) -> None:
    for key in table:
        if key not in known_keys:
            raise ConfigError(f"unknown key {prefix}{key}")

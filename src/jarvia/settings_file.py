"""Reads and changes single settings of the config file, and keeps the rest of the file as it is.

A setting is named by its section and its key, such as `character.address`.
"""

import os
import re
import shutil
import tomllib
from collections.abc import Iterator
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError

from jarvia.config import load_config
from jarvia.settings._checks import ConfigError
from jarvia.settings._example import example_config

BY_HAND_ONLY = "This setting is changed by hand only."
# These decide what code runs, so a voice must never change them. `brain.extra_args` can also
# switch the guard off, with a second `--settings`.
_SECTIONS_CHANGED_BY_HAND = frozenset({"update"})
_KEYS_CHANGED_BY_HAND = frozenset({"brain.command", "brain.extra_args"})

_COMMENT_SIGN = re.compile(r"^#[ \t]*")


def current_settings(path: Path) -> dict[str, object]:
    """Every setting that exists, with its value in the file or else its default."""
    document = _parse(_read(path)).unwrap()
    settings = {}
    for section, defaults in tomllib.loads(example_config()).items():
        table = document.get(section, {})
        _require_section(table, section)
        for name, default in defaults.items():
            settings[f"{section}.{name}"] = table.get(name, default)
    return settings


def current_setting(path: Path, key: str) -> object:
    settings = current_settings(path)
    if key not in settings:
        raise _unknown_key(key)
    return settings[key]


def change_setting(path: Path, key: str, value_text: str) -> None:
    """Write one setting. Raise `ConfigError` and write nothing if Jarvia could not use it."""
    section, _, name = key.partition(".")
    if section in _SECTIONS_CHANGED_BY_HAND or key in _KEYS_CHANGED_BY_HAND:
        raise ConfigError(BY_HAND_ONLY)
    if name not in tomllib.loads(example_config()).get(section, {}):
        raise _unknown_key(key)
    document = _document_with_place_for(section, name, _read(path))
    _put_value(document[section], name, _value_from(value_text))
    _write_if_usable(path, tomlkit.dumps(document))


def toml_text(value: object) -> str:
    """The value as it stands in the file, always on one line."""
    return tomlkit.item(value).as_string()


def _unknown_key(key: str) -> ConfigError:
    return ConfigError(f"unknown key {key}")


def _read(path: Path) -> str:
    try:
        # Not read_text(), which would replace the line ends of the owner's file.
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return ""
    except OSError as error:
        raise ConfigError(f"the file cannot be read: {error.strerror}") from error
    except UnicodeDecodeError as error:
        raise ConfigError(f"the file is not valid TOML: {error}") from error


def _parse(text: str) -> tomlkit.TOMLDocument:
    try:
        return tomlkit.parse(text)
    except TOMLKitError as error:
        raise ConfigError(f"the file is not valid TOML: {error}") from error


def _document_with_place_for(section: str, name: str, text: str) -> tomlkit.TOMLDocument:
    """The parsed file with the section in it, and with a line for the setting where possible."""
    document = _parse(text)
    table = document.get(section, {})
    _require_section(table, section)
    if name in table:
        return document
    if section not in document:
        return _parse(f"{text.rstrip()}\n\n[{section}]\n".lstrip())
    for changed_text in [
        *_texts_with_uncommented(name, text),
        *_texts_with_line_below_header(section, name, text),
    ]:
        try:
            candidate = tomlkit.parse(changed_text)
        except TOMLKitError:
            continue
        # The same name can also stand in a comment of another section.
        if name in candidate.get(section, {}):
            return candidate
    return document


def _texts_with_line_below_header(section: str, name: str, text: str) -> Iterator[str]:
    """The text once for each header of the section, with a line for the setting below it.

    tomlkit would add the setting at the end of the section, below a comment that belongs to
    the next one.
    """
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if re.match(rf"[ \t]*\[[ \t]*{re.escape(section)}[ \t]*\]", line):
            line_end = "\r\n" if line.endswith("\r\n") else "\n"
            header = line.rstrip("\r\n") + line_end
            yield "".join([*lines[:index], header, f"{name} = 0{line_end}", *lines[index + 1 :]])


def _texts_with_uncommented(name: str, text: str) -> Iterator[str]:
    """The text once for each line such as `#name = "x"`, with the `#` of that line removed."""
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        setting_line = _COMMENT_SIGN.sub("", line)
        if setting_line != line and re.match(rf"{re.escape(name)}[ \t]*=", setting_line):
            yield "".join([*lines[:index], setting_line, *lines[index + 1 :]])


def _require_section(table: object, section: str) -> None:
    if not isinstance(table, dict):
        raise ConfigError(f"{section} must be a section, written as [{section}]")


def _value_from(value_text: str) -> object:
    try:
        table = tomllib.loads(f"value = {value_text}")
    except tomllib.TOMLDecodeError:
        return value_text
    # A text with line breaks could hold more settings than the one that the owner heard.
    return table["value"] if len(table) == 1 else value_text


def _put_value(table: dict, name: str, value: object) -> None:
    old_value = table.get(name)
    if isinstance(old_value, list) and isinstance(value, list):
        # A new list would lose the comments between the entries of the old one.
        for index in reversed(range(len(old_value))):
            if old_value[index] not in value:
                del old_value[index]
        for entry in value[len(old_value) :]:
            old_value.append(entry)
        if old_value == value:
            return
    table[name] = value


def _write_if_usable(path: Path, text: str) -> None:
    # The file can be a link, for example into a folder with the owner's other settings.
    real_path = path.resolve()
    temporary_path = real_path.with_name(f"{real_path.name}.{os.getpid()}.tmp")
    try:
        temporary_path.write_bytes(text.encode("utf-8"))
        _require_usable(temporary_path)
        if real_path.exists():
            shutil.copymode(real_path, temporary_path)
        temporary_path.replace(real_path)
    except OSError as error:
        raise ConfigError(f"the file cannot be written: {error.strerror}") from error
    finally:
        temporary_path.unlink(missing_ok=True)


def _require_usable(temporary_path: Path) -> None:
    try:
        load_config(temporary_path)
    except ConfigError as error:
        # Jarvia says this out loud, and nobody knows the temporary file.
        raise ConfigError(str(error).removeprefix(f"{temporary_path}: ")) from error

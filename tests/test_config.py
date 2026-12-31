import importlib
from pathlib import Path

import pytest

from jarvia import settings
from jarvia.config import EXAMPLE_CONFIG, ConfigError, default_config_path, load_config
from jarvia.discovery import IncompleteModule

MADE_UP_SECTION = """
from dataclasses import dataclass

SECTION = "made_up"
EXAMPLE = ""


@dataclass(frozen=True)
class MadeUpConfig:
    size: int


def from_table(table):
    return MadeUpConfig(table.get("size", 1))
"""


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "config.toml"


@pytest.mark.parametrize(("content", "size"), [("[made_up]\nsize = 3\n", 3), ("", 1)])
def test_section_returns_the_dataclass_of_a_module_that_is_not_listed_anywhere(
    add_module, config_path, content, size
):
    add_module(settings, "made_up", MADE_UP_SECTION)
    config_path.write_text(content)

    config = load_config(config_path)

    made_up_config = importlib.import_module("jarvia.settings.made_up").MadeUpConfig
    assert config.section(made_up_config) == made_up_config(size)


def test_a_settings_module_without_section_fails_at_start_and_is_named(add_module, config_path):
    add_module(settings, "made_up", MADE_UP_SECTION.replace('SECTION = "made_up"', ""))

    with pytest.raises(IncompleteModule, match=r"^jarvia\.settings\.made_up must define SECTION$"):
        load_config(config_path)


def test_the_example_config_is_the_text_that_the_owner_knows():
    assert EXAMPLE_CONFIG == (
        "[brain]\n"
        'folder = "~/jarvia-helper"  # optional\n'
        'command = "claude"           # optional\n'
        "extra_args = []              # optional\n"
    )


def test_a_missing_file_gives_every_setting_its_default(config_path, tmp_path):
    empty_path = tmp_path / "empty.toml"
    empty_path.write_text("")

    assert load_config(config_path) == load_config(empty_path)


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"[brain\n", "not valid TOML"),
        (b'[brain]\nfolder = "\xff"\n', "not valid TOML"),
        (b'[brain]\nfolder = "/"\n[brian]\n', "unknown key brian"),
    ],
)
def test_a_wrong_file_is_an_error_that_names_the_file_and_the_problem(
    config_path, content, problem
):
    config_path.write_bytes(content)

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert problem in str(error_info.value)


def test_a_file_that_cannot_be_read_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="cannot be read"):
        load_config(tmp_path)


def test_default_path_is_in_the_home_folder(monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", "/made-up/home")

    assert default_config_path() == Path("/made-up/home/.config/jarvia/config.toml")


def test_default_path_follows_xdg_config_home(monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", "/made-up/settings")

    assert default_config_path() == Path("/made-up/settings/jarvia/config.toml")

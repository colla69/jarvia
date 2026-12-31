import dataclasses
import importlib
import itertools
import re
import tomllib
from pathlib import Path

import pytest

import jarvia
from jarvia import settings
from jarvia.config import ConfigError, default_config_path, load_config, old_settings_note
from jarvia.discovery import IncompleteModule
from jarvia.settings._example import commented_example_config, example_config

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


def test_the_example_config_shows_every_setting_with_its_default(config_path, tmp_path):
    config_path.write_text(example_config())

    config = load_config(config_path)

    assert config == load_config(tmp_path / "missing.toml")
    tables = tomllib.loads(example_config())
    shown_names = sorted(sorted(table) for table in tables.values())
    assert shown_names == sorted(
        sorted(field.name for field in dataclasses.fields(section_type))
        for section_type in config.sections
    )


def test_each_setting_of_the_example_has_one_comment_line():
    lines = example_config().splitlines()
    for before, line in itertools.pairwise(lines):
        if re.match(r"\w", line):
            assert before.startswith("# ")
            assert "#" not in line


def test_the_commented_example_has_every_section_but_changes_no_setting():
    tables = tomllib.loads(commented_example_config())

    assert tables == dict.fromkeys(tomllib.loads(example_config()), {})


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


def test_default_path_is_in_the_helper_folder(made_up_home, monkeypatch):
    assert default_config_path() == made_up_home / "jarvia-helper" / "config.toml"

    monkeypatch.setenv("JARVIA_HOME", "/made-up/helper")

    assert default_config_path() == Path("/made-up/helper/config.toml")


@pytest.mark.parametrize("settings_folder", [".config", "other-settings"])
def test_a_settings_file_in_the_old_place_gets_a_note(made_up_home, monkeypatch, settings_folder):
    if settings_folder != ".config":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(made_up_home / settings_folder))
    old_path = made_up_home / settings_folder / "jarvia" / "config.toml"
    new_path = made_up_home / "jarvia-helper" / "config.toml"
    assert old_settings_note(new_path) is None
    old_path.parent.mkdir(parents=True)
    old_path.write_text("")

    assert old_settings_note(new_path) == (
        f"Your settings are still in {old_path}. Move them to {new_path}; "
        "the old file is not read any more."
    )
    assert old_settings_note(old_path) is None


def test_nothing_else_in_the_code_uses_a_hidden_settings_folder():
    """Only the folder of the note and of the systemd unit, and the guard's list of secrets."""
    package = Path(jarvia.__file__).parent
    uses = {
        (path.name, line.strip())
        for path in package.rglob("*")
        if path.is_file() and path.suffix != ".pyc"
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.search(r"(?<!\w)\.config\b", line) or "XDG_CONFIG_HOME" in line
    }

    assert {name for name, _ in uses} == {"config.py", "protected_paths.py"}
    assert [line for name, line in uses if name == "config.py"] == [
        'return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")'
    ]
    assert not [line for name, line in uses if name == "protected_paths.py" and "jarvia" in line]

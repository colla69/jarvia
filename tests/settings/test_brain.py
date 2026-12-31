from pathlib import Path

import pytest

from jarvia.config import EXAMPLE_CONFIG, ConfigError, load_config
from jarvia.settings.brain import BrainConfig


def test_reads_every_setting(config_path, tmp_path):
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\ncommand = "other"\nextra_args = ["--model", "x"]\n'
    )

    brain = load_config(config_path).section(BrainConfig)

    assert brain.folder == tmp_path
    assert brain.command == "other"
    assert brain.extra_args == ("--model", "x")


def test_optional_settings_have_defaults(config_path, tmp_path):
    config_path.write_text(f'[brain]\nfolder = "{tmp_path}"\n')

    brain = load_config(config_path).section(BrainConfig)

    assert brain.command == "claude"
    assert brain.extra_args == ()


def test_expands_the_home_folder(config_path, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config_path.write_text('[brain]\nfolder = "~/helper"\n')

    assert load_config(config_path).section(BrainConfig).folder == tmp_path / "helper"


def test_the_folder_does_not_have_to_exist(config_path):
    config_path.write_text('[brain]\nfolder = "/made-up/folder"\n')

    assert load_config(config_path).section(BrainConfig).folder == Path("/made-up/folder")


@pytest.mark.parametrize("content", ["", '[brain]\ncommand = "claude"\n', EXAMPLE_CONFIG])
def test_the_folder_has_a_default_that_the_example_shows(
    config_path, tmp_path, monkeypatch, content
):
    monkeypatch.setenv("HOME", str(tmp_path))
    config_path.write_text(content)

    assert load_config(config_path).section(BrainConfig).folder == tmp_path / "jarvia-helper"


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ('[brain]\nfolder = ""\n', "brain.folder must start with"),
        ('[brain]\nfolder = "."\n', "brain.folder must start with"),
        ('[brain]\nfolder = "/"\nfodler = "/"\n', "unknown key brain.fodler"),
        ('brain = "/"\n', "brain must be a section"),
        ("[brain]\nfolder = 3\n", "brain.folder must be a text"),
        ('[brain]\nfolder = "/"\ncommand = 3\n', "brain.command must be a text"),
        ('[brain]\nfolder = "/"\nextra_args = "-x"\n', "brain.extra_args must be a list of texts"),
        ('[brain]\nfolder = "/"\nextra_args = [3]\n', "brain.extra_args must be a list of texts"),
    ],
)
def test_a_wrong_brain_is_an_error_that_names_the_file_and_the_problem(
    config_path, content, problem
):
    config_path.write_text(content)

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert problem in str(error_info.value)

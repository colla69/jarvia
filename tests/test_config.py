from pathlib import Path

import pytest

from jarvia.config import EXAMPLE_CONFIG, ConfigError, default_config_path, load_config


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "config.toml"


def test_reads_every_setting(config_path, tmp_path):
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\ncommand = "other"\nextra_args = ["--model", "x"]\n'
    )

    brain = load_config(config_path).brain

    assert brain.folder == tmp_path
    assert brain.command == "other"
    assert brain.extra_args == ("--model", "x")


def test_optional_settings_have_defaults(config_path, tmp_path):
    config_path.write_text(f'[brain]\nfolder = "{tmp_path}"\n')

    brain = load_config(config_path).brain

    assert brain.command == "claude"
    assert brain.extra_args == ()


def test_reads_the_character(config_path):
    config_path.write_text(
        '[brain]\nfolder = "/"\n[character]\nname = "Ada"\naddress = "captain"\n'
    )

    character = load_config(config_path).character

    assert character.name == "Ada"
    assert character.address == "captain"


@pytest.mark.parametrize("character_section", ["", "[character]\n"])
def test_the_character_has_defaults(config_path, character_section):
    config_path.write_text(f'[brain]\nfolder = "/"\n{character_section}')

    character = load_config(config_path).character

    assert character.name == "Jarvia"
    assert character.address == "sir"


def test_reads_the_attention(config_path):
    config_path.write_text(
        '[brain]\nfolder = "/"\n[attention]\nnames = ["ada", "eda"]\nwindow_seconds = 7.5\n'
    )

    attention = load_config(config_path).attention

    assert attention.names == ("ada", "eda")
    assert attention.window_seconds == 7.5


@pytest.mark.parametrize("attention_section", ["", "[attention]\n"])
def test_the_attention_has_defaults(config_path, attention_section):
    config_path.write_text(f'[brain]\nfolder = "/"\n{attention_section}')

    attention = load_config(config_path).attention

    assert attention.names == ("jarvia", "jarvis", "java")
    assert attention.window_seconds == 20


def test_the_attention_window_can_be_zero(config_path):
    config_path.write_text('[brain]\nfolder = "/"\n[attention]\nwindow_seconds = 0\n')

    assert load_config(config_path).attention.window_seconds == 0


@pytest.mark.parametrize(
    ("attention_line", "problem"),
    [
        ("nmaes = []", "unknown key attention.nmaes"),
        ('names = "jarvia"', "attention.names must be a list"),
        ("names = []", "attention.names must be a list"),
        ("names = [3]", "attention.names must be a list"),
        ('names = ["jarvia", " "]', "attention.names must be a list"),
        ('window_seconds = "20"', "attention.window_seconds must be a number"),
        ("window_seconds = true", "attention.window_seconds must be a number"),
        ("window_seconds = -1", "attention.window_seconds must be a number"),
        ("window_seconds = nan", "attention.window_seconds must be a number"),
    ],
)
def test_a_wrong_attention_setting_is_an_error_that_names_the_key(
    config_path, attention_line, problem
):
    config_path.write_text(f'[brain]\nfolder = "/"\n[attention]\n{attention_line}\n')

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


@pytest.mark.parametrize("seconds", [0, 0.5, 3])
def test_reads_the_wait_before_an_acknowledgement(config_path, seconds):
    config_path.write_text(
        f'[brain]\nfolder = "/"\n[conversation]\nacknowledge_after_seconds = {seconds}\n'
    )

    assert load_config(config_path).conversation.acknowledge_after_seconds == seconds


@pytest.mark.parametrize("conversation_section", ["", "[conversation]\n"])
def test_the_wait_before_an_acknowledgement_has_a_default(config_path, conversation_section):
    config_path.write_text(f'[brain]\nfolder = "/"\n{conversation_section}')

    assert load_config(config_path).conversation.acknowledge_after_seconds == 2.0


@pytest.mark.parametrize(
    ("conversation_line", "problem"),
    [
        ("acknowledge_after = 2", "unknown key conversation.acknowledge_after"),
        ('acknowledge_after_seconds = "2"', "conversation.acknowledge_after_seconds must be a n"),
        ("acknowledge_after_seconds = true", "conversation.acknowledge_after_seconds must be a n"),
        ("acknowledge_after_seconds = -1", "conversation.acknowledge_after_seconds must be a n"),
        ("acknowledge_after_seconds = nan", "conversation.acknowledge_after_seconds must be a n"),
    ],
)
def test_a_wrong_conversation_setting_is_an_error_that_names_the_key(
    config_path, conversation_line, problem
):
    config_path.write_text(f'[brain]\nfolder = "/"\n[conversation]\n{conversation_line}\n')

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


def test_reads_the_watch(config_path):
    config_path.write_text(
        '[watch]\nrepositories = ["ada/engine", "ada/loom.js"]\n'
        'labels = ["done"]\nevery_seconds = 30\n'
    )

    watch = load_config(config_path).watch

    assert watch.repositories == ("ada/engine", "ada/loom.js")
    assert watch.labels == ("done",)
    assert watch.every_seconds == 30


@pytest.mark.parametrize("watch_section", ["", "[watch]\n", "[watch]\nrepositories = []\n"])
def test_the_watch_has_defaults(config_path, watch_section):
    config_path.write_text(watch_section)

    watch = load_config(config_path).watch

    assert watch.repositories == ()
    assert watch.labels == ("on-dev", "needs-input")
    assert watch.every_seconds == 60


@pytest.mark.parametrize(
    ("watch_line", "problem"),
    [
        ("repos = []", "unknown key watch.repos"),
        ('repositories = "ada/engine"', "watch.repositories must be a list"),
        ("repositories = [3]", "watch.repositories must be a list"),
        ('repositories = ["engine"]', "watch.repositories must be a list"),
        ('repositories = ["https://github.com/ada/engine"]', "watch.repositories must be a list"),
        ("labels = []", "watch.labels must be a list"),
        ('labels = "on-dev"', "watch.labels must be a list"),
        ('labels = [" "]', "watch.labels must be a list"),
        ("every_seconds = 29", "watch.every_seconds must be a number of 30 or more"),
        ('every_seconds = "60"', "watch.every_seconds must be a number"),
        ("every_seconds = true", "watch.every_seconds must be a number"),
        ("every_seconds = nan", "watch.every_seconds must be a number"),
    ],
)
def test_a_wrong_watch_setting_is_an_error_that_names_the_key(config_path, watch_line, problem):
    config_path.write_text(f"[watch]\n{watch_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


def test_expands_the_home_folder(config_path, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config_path.write_text('[brain]\nfolder = "~/helper"\n')

    assert load_config(config_path).brain.folder == tmp_path / "helper"


def test_the_folder_does_not_have_to_exist(config_path):
    config_path.write_text('[brain]\nfolder = "/made-up/folder"\n')

    assert load_config(config_path).brain.folder == Path("/made-up/folder")


@pytest.mark.parametrize("content", ["", '[brain]\ncommand = "claude"\n', EXAMPLE_CONFIG])
def test_the_folder_has_a_default_that_the_example_shows(
    config_path, tmp_path, monkeypatch, content
):
    monkeypatch.setenv("HOME", str(tmp_path))
    config_path.write_text(content)

    assert load_config(config_path).brain.folder == tmp_path / "jarvia-helper"


def test_a_missing_file_gives_every_setting_its_default(config_path, tmp_path):
    empty_path = tmp_path / "empty.toml"
    empty_path.write_text("")

    assert load_config(config_path) == load_config(empty_path)


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"[brain\n", "not valid TOML"),
        (b'[brain]\nfolder = "\xff"\n', "not valid TOML"),
        (b'[brain]\nfolder = ""\n', "brain.folder must start with"),
        (b'[brain]\nfolder = "."\n', "brain.folder must start with"),
        (b'[brain]\nfolder = "/"\nfodler = "/"\n', "unknown key brain.fodler"),
        (b'[brain]\nfolder = "/"\n[brian]\n', "unknown key brian"),
        (b'brain = "/"\n', "brain must be a section"),
        (b"[brain]\nfolder = 3\n", "brain.folder must be a text"),
        (b'[brain]\nfolder = "/"\ncommand = 3\n', "brain.command must be a text"),
        (b'[brain]\nfolder = "/"\nextra_args = "-x"\n', "brain.extra_args must be a list of texts"),
        (b'[brain]\nfolder = "/"\nextra_args = [3]\n', "brain.extra_args must be a list of texts"),
        (b'attention = "x"\n[brain]\nfolder = "/"\n', "attention must be a section"),
        (b'conversation = "x"\n[brain]\nfolder = "/"\n', "conversation must be a section"),
        (b'watch = "x"\n[brain]\nfolder = "/"\n', "watch must be a section"),
        (b'character = "x"\n[brain]\nfolder = "/"\n', "character must be a section"),
        (b'[brain]\nfolder = "/"\n[character]\nnmae = "x"\n', "unknown key character.nmae"),
        (b'[brain]\nfolder = "/"\n[character]\nname = 3\n', "character.name must be a text"),
        (b'[brain]\nfolder = "/"\n[character]\nname = ""\n', "character.name must not be empty"),
        (b'[brain]\nfolder = "/"\n[character]\naddress = 3\n', "character.address must be a text"),
        (
            b'[brain]\nfolder = "/"\n[character]\naddress = " "\n',
            "character.address must not be empty",
        ),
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

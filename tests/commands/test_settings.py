import pytest

from jarvia.cli import main
from jarvia.settings_file import current_settings


def test_set_changes_the_file_and_prints_the_line_to_say(config_path, capsys):
    assert main(["settings", "set", "character.address", "boss"]) == 0

    assert capsys.readouterr() == (
        "character.address is now boss. It takes effect when I restart.\n",
        "",
    )
    assert current_settings(config_path)["character.address"] == "boss"


def test_the_model_takes_effect_without_a_restart(config_path, capsys):
    assert main(["settings", "set", "brain.model", "sonnet"]) == 0

    assert capsys.readouterr().out == (
        "brain.model is now sonnet. It takes effect before the next question.\n"
    )
    assert current_settings(config_path)["brain.model"] == "sonnet"


def test_set_prints_a_list_as_it_stands_in_the_file(config_path, capsys):
    assert main(["settings", "set", "watch.repositories", '["ada/website","ada/engine"]']) == 0

    assert capsys.readouterr().out == (
        'watch.repositories is now ["ada/website", "ada/engine"]. It takes effect when I restart.\n'
    )


@pytest.mark.parametrize(
    ("key", "value", "problem"),
    [
        ("watch.every_seconds", "-5", "watch.every_seconds must be a number of 30 or more"),
        ("brain.command", "sh", "This setting is changed by hand only."),
        ("update.channel", "dev", "This setting is changed by hand only."),
    ],
)
def test_a_refused_value_prints_why_and_changes_nothing(config_path, capsys, key, value, problem):
    before = config_path.read_text()

    assert main(["settings", "set", key, value]) == 1

    assert capsys.readouterr() == ("", f"{problem}\n")
    assert config_path.read_text() == before


@pytest.mark.parametrize(
    ("key", "line"),
    [
        ("character.address", "sir"),
        ("watch.repositories", '["ada/website"]'),
        ("watch.every_seconds", "60"),
        ("brain.command", "claude"),
    ],
)
def test_get_prints_the_current_value(config_path, capsys, key, line):
    config_path.write_text('[watch]\nrepositories = ["ada/website"]\nevery_seconds = 60\n')

    assert main(["settings", "get", key]) == 0

    assert capsys.readouterr() == (f"{line}\n", "")


def test_get_of_an_unknown_key_fails(config_path, capsys):
    assert main(["settings", "get", "character.adress"]) == 1

    assert capsys.readouterr() == ("", "unknown key character.adress\n")


def test_list_prints_every_key_with_its_value_on_one_line(config_path, capsys):
    config_path.write_text('[character]\naddress = "two\\nlines"\n')

    assert main(["settings", "list"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert 'character.address = "two\\nlines"' in lines
    assert "watch.repositories = []" in lines
    assert [line.split(" = ")[0] for line in lines] == list(current_settings(config_path))


@pytest.mark.parametrize("arguments", [["get", "character.name"], ["list"]])
def test_reading_changes_nothing(tmp_path, monkeypatch, arguments):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path / "missing"))

    assert main(["settings", *arguments]) == 0

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("arguments", [["set", "character.name", "x"], ["list"]])
def test_a_wrong_helper_folder_is_an_error(monkeypatch, capsys, arguments):
    monkeypatch.setenv("JARVIA_HOME", "made-up/helper")

    assert main(["settings", *arguments]) == 1

    assert capsys.readouterr().err.startswith("JARVIA_HOME must start with")


def test_a_file_that_cannot_be_written_is_an_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path / "missing"))

    assert main(["settings", "set", "character.name", "Computer"]) == 1

    assert "the file cannot be written" in capsys.readouterr().err


def test_settings_take_no_other_config():
    with pytest.raises(SystemExit) as refusal:
        main(["settings", "list", "--config", "other.toml"])

    assert refusal.value.code == 2


def test_settings_without_an_action_prints_the_help_of_jarvia_and_succeeds(capsys):
    assert main(["settings"]) == 0

    assert "usage: jarvia [-h]" in capsys.readouterr().out

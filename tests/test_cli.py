import io
import json

import pytest

from fakes import FakeBrain
from jarvia import __version__
from jarvia.cli import main
from jarvia.config import EXAMPLE_CONFIG


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """The default config file of this test. It names a folder that exists."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "jarvia" / "config.toml"
    path.parent.mkdir()
    path.write_text(f'[brain]\nfolder = "{tmp_path}"\n')
    return path


def test_version_flag_prints_the_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"jarvia {__version__}"


def test_no_arguments_prints_help_and_succeeds(capsys):
    assert main([]) == 0
    assert "usage: jarvia" in capsys.readouterr().out


def test_chat_prints_the_answers_in_order_and_closes_the_brain(
    config_path, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\nThanks\n"))
    brain = FakeBrain([["It is done. Tests", " pass."], ["You are welcome."]])
    received_folders = []

    def create_brain(settings):
        received_folders.append(settings.folder)
        return brain

    assert main(["chat"], create_brain) == 0

    assert capsys.readouterr().out == "It is done.\nTests pass.\nYou are welcome.\n"
    assert brain.questions == ["How is the build?", "Thanks"]
    assert brain.is_closed
    assert received_folders == [tmp_path]


def test_chat_passes_the_settings_to_the_claude_command(
    config_path, tmp_path, fake_claude, monkeypatch, capsys
):
    report_path = tmp_path / "report.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_REPORT", str(report_path))
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\n"))
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\ncommand = "{fake_claude}"\nextra_args = ["--made-up"]\n'
    )

    assert main(["chat"]) == 0

    assert capsys.readouterr().out == "It is done.\n"
    start = json.loads(report_path.read_text().splitlines()[0])
    assert start["folder"] == str(tmp_path.resolve())
    assert start["arguments"][-1] == "--made-up"


def test_chat_reads_the_config_file_named_on_the_command_line(config_path, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    other_path = tmp_path / "other.toml"
    other_path.write_text(f'[brain]\nfolder = "{tmp_path}"\ncommand = "other"\n')
    received_commands = []

    def create_brain(settings):
        received_commands.append(settings.command)
        return FakeBrain([])

    assert main(["chat", "--config", str(other_path)], create_brain) == 0
    assert received_commands == ["other"]


def test_chat_closes_the_brain_and_succeeds_after_ctrl_c(config_path, monkeypatch):
    class InterruptedStream(io.StringIO):
        def readline(self, *args):
            raise KeyboardInterrupt

    monkeypatch.setattr("sys.stdin", InterruptedStream())
    brain = FakeBrain([])

    assert main(["chat"], lambda settings: brain) == 0
    assert brain.is_closed


def test_chat_without_a_config_says_how_to_create_it(config_path, capsys):
    config_path.unlink()

    def create_brain(settings):
        pytest.fail("the brain was created without a config")

    assert main(["chat"], create_brain) == 2

    output = capsys.readouterr()
    assert output.out == ""
    problem, hint, example = output.err.split("\n", 2)
    assert "does not exist" in problem
    assert str(config_path) in hint
    assert example == EXAMPLE_CONFIG

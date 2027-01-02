import os
import signal

import pytest

from jarvia.cli import main


@pytest.fixture
def session_config(tmp_path, fake_claude, monkeypatch):
    """A helper folder with one made-up project, and a fake `claude` that stays alive."""
    helper = tmp_path / "helper"
    (tmp_path / "work" / "makeMyTaxes").mkdir(parents=True)
    helper.mkdir()
    (helper / "projects.txt").write_text(f"{tmp_path / 'work'}\n")
    monkeypatch.setenv("JARVIA_HOME", str(helper))
    (helper / "config.toml").write_text(f'[brain]\ncommand = "{fake_claude}"\n')
    monkeypatch.setenv("FAKE_CLAUDE_IGNORES_CLOSED_STDIN", "1")
    monkeypatch.setattr("jarvia.sessions.STARTUP_WAIT_SECONDS", 0.1)
    yield helper
    for pid_file in (helper / "sessions").glob("*.pid"):
        pid = int(pid_file.read_text())
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)


def test_session_open_prints_the_line_to_say(session_config, capsys):
    assert main(["session", "open", "make", "my", "taxes"]) == 0

    assert capsys.readouterr().out == "Opened a session in makeMyTaxes.\n"
    assert (session_config / "sessions" / "makeMyTaxes.pid").exists()


def test_session_open_with_a_model_says_it(session_config, capsys):
    assert main(["session", "open", "makeMyTaxes", "--model", "sonnet", "--effort", "low"]) == 0

    said = capsys.readouterr().out
    assert said == "Opened a session in makeMyTaxes, on sonnet with low effort.\n"
    assert (session_config / "sessions" / "makeMyTaxes.settings.json").exists()


def test_session_open_refuses_max_effort_in_one_line(session_config, capsys):
    assert main(["session", "open", "makeMyTaxes", "--effort", "max"]) == 1

    output = capsys.readouterr()
    assert output.err == (
        "A session that I open takes the effort low, medium, high, xhigh, not max.\n"
    )
    assert not (session_config / "sessions").exists()


def test_session_open_fails_when_the_session_ends_at_once(
    session_config, tmp_path, monkeypatch, capsys
):
    command = tmp_path / "ending-claude"
    command.write_text("#!/bin/sh\necho 'Made-up trust problem' >&2\nexit 1\n")
    command.chmod(0o755)
    (session_config / "config.toml").write_text(f'[brain]\ncommand = "{command}"\n')
    monkeypatch.setattr("jarvia.sessions.STARTUP_WAIT_SECONDS", 5)

    assert main(["session", "open", "makeMyTaxes"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "The session in makeMyTaxes ended at once: Made-up trust problem\n"
    assert not (session_config / "sessions" / "makeMyTaxes.pid").exists()


def test_session_open_of_a_running_session_says_so_and_succeeds(session_config, capsys):
    main(["session", "open", "makeMyTaxes"])
    capsys.readouterr()

    assert main(["session", "open", "makeMyTaxes"]) == 0

    assert capsys.readouterr().out == "A session in makeMyTaxes is already running.\n"


def test_session_list_names_the_running_sessions(session_config, capsys):
    assert main(["session", "list"]) == 0
    assert capsys.readouterr().out == "No session that I started is running.\n"

    main(["session", "open", "makeMyTaxes"])
    capsys.readouterr()

    assert main(["session", "list"]) == 0
    assert capsys.readouterr().out == "Running sessions that I started: makeMyTaxes.\n"


def test_session_stop_prints_the_line_to_say(session_config, capsys):
    main(["session", "open", "makeMyTaxes"])
    pid = int((session_config / "sessions" / "makeMyTaxes.pid").read_text())
    capsys.readouterr()

    assert main(["session", "stop", "makeMyTaxes"]) == 0

    assert capsys.readouterr().out == "Stopped the session in makeMyTaxes.\n"
    os.waitpid(pid, 0)


@pytest.mark.parametrize(
    "arguments",
    [["session", "open", "unknown"], ["session", "stop", "makeMyTaxes"]],
)
def test_a_session_error_prints_one_line_to_stderr_and_fails(session_config, arguments, capsys):
    assert main(arguments) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1


def test_session_open_without_project_folders_says_where_to_add_them(session_config, capsys):
    (session_config / "projects.txt").unlink()

    assert main(["session", "open", "makeMyTaxes"]) == 1

    assert capsys.readouterr().err == (
        "I do not know your project folders yet. Add them to projects.txt in the helper folder.\n"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        ["session", "open", "makeMyTaxes", "--config", "other.toml"],
        ["session", "stop", "makeMyTaxes", "--config", "other.toml"],
        ["session", "list", "--config", "other.toml"],
    ],
)
def test_session_actions_refuse_another_config(session_config, arguments):
    with pytest.raises(SystemExit) as refusal:
        main(arguments)

    assert refusal.value.code == 2


def test_session_without_an_action_prints_the_help_of_jarvia_and_succeeds(capsys):
    assert main(["session"]) == 0

    assert "usage: jarvia [-h]" in capsys.readouterr().out


def test_session_model_refuses_a_bad_value_before_it_looks(session_config, capsys, monkeypatch):
    def no_lookup(command):
        raise AssertionError("looked up the sessions")

    monkeypatch.setattr("jarvia.commands.session.read_running_sessions", no_lookup)

    assert main(["session", "model", "alpha", "--effort", "hardest"]) == 0

    assert capsys.readouterr().out.startswith("The effort is one of low, medium")


def test_session_model_says_why_it_typed_nothing(session_config, capsys, monkeypatch):
    monkeypatch.setattr("jarvia.commands.session.read_running_sessions", lambda command: [])

    assert main(["session", "model", "alpha", "--model", "sonnet"]) == 0

    said = capsys.readouterr().out
    assert said in (
        "No session on this machine is called alpha.\n",
        "On this system I cannot type into a terminal yet, only into Konsole on Linux.\n",
    )

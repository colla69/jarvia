import json
import os
import re
import signal
import subprocess
import sys
import time

import pytest

from jarvia.claude_brain import BrainChoice
from jarvia.sessions import (
    NoProjectFolders,
    ProjectNotFound,
    RefusedChoice,
    SessionAlreadyRunning,
    SessionEndedAtOnce,
    SessionError,
    UnknownSession,
    find_project,
    open_session,
    running_sessions,
    stop_session,
)

WAIT_SECONDS = 5


@pytest.fixture
def helper_folder(tmp_path):
    folder = tmp_path / "helper"
    folder.mkdir()
    return folder


@pytest.fixture
def projects(tmp_path, helper_folder):
    """Two parent folders with made-up projects, listed in the helper's projects.txt."""
    work = tmp_path / "work"
    private = tmp_path / "private"
    for project in [work / "makeMyTaxes", work / "garden_planner", private / "recipe-box"]:
        project.mkdir(parents=True)
    (work / "notes.txt").write_text("not a project")
    (helper_folder / "projects.txt").write_text(
        f"# my project folders\n\n{work}\n  {private}  \n{tmp_path / 'gone'}\n"
    )
    return {"work": work, "private": private}


@pytest.fixture
def staying_alive(fake_claude, monkeypatch, tmp_path):
    """The fake `claude` keeps running, as a Remote Control session does, and reports its start."""
    report_path = tmp_path / "report.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_REPORT", str(report_path))
    monkeypatch.setenv("FAKE_CLAUDE_IGNORES_CLOSED_STDIN", "1")
    monkeypatch.setattr("jarvia.sessions.STARTUP_WAIT_SECONDS", 0.1)
    yield report_path
    for pid_file in tmp_path.glob("helper/sessions/*.pid"):
        _end(int(pid_file.read_text()))


def _end(pid):
    try:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    except (ProcessLookupError, ChildProcessError):
        pass


def _wait_for_report(report_path):
    _wait_until(lambda: report_path.exists() and report_path.read_text().endswith("\n"))
    return json.loads(report_path.read_text().splitlines()[0])


def _wait_until(condition):
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, "the fake claude did not do it in time"
        time.sleep(0.05)


@pytest.mark.parametrize(
    "spoken_name", ["makeMyTaxes", "makemytaxes", "MAKE MY TAXES", "make-my_taxes", "Make My-Taxes"]
)
def test_a_project_matches_without_regard_to_case_spaces_dashes_and_underscores(
    spoken_name, projects, helper_folder
):
    assert find_project(spoken_name, helper_folder) == projects["work"] / "makeMyTaxes"


@pytest.mark.parametrize("spoken_name", ["garden planner", "Recipe Box", "recipe_box"])
def test_projects_come_from_every_listed_parent_folder(spoken_name, projects, helper_folder):
    assert find_project(spoken_name, helper_folder).parent in projects.values()


def test_a_file_in_a_parent_folder_is_no_project(projects, helper_folder):
    with pytest.raises(ProjectNotFound):
        find_project("notes.txt", helper_folder)


def test_no_match_names_the_closest_folders_and_never_guesses(projects, helper_folder):
    with pytest.raises(ProjectNotFound) as error_info:
        find_project("taxes", helper_folder)

    message = str(error_info.value)
    assert "makeMyTaxes" in message
    assert "garden_planner" in message


def test_no_match_names_at_most_five_folders(tmp_path, helper_folder):
    parent = tmp_path / "many"
    for number in range(8):
        (parent / f"project{number}").mkdir(parents=True)
    (helper_folder / "projects.txt").write_text(f"{parent}\n")

    with pytest.raises(ProjectNotFound) as error_info:
        find_project("something else", helper_folder)

    assert len(re.findall(r"project\d", str(error_info.value))) == 5


def test_several_matches_name_them_and_never_guess(projects, helper_folder):
    (projects["private"] / "make_my_taxes").mkdir()

    with pytest.raises(ProjectNotFound) as error_info:
        find_project("make my taxes", helper_folder)

    message = str(error_info.value)
    assert "makeMyTaxes" in message
    assert "make_my_taxes" in message


def test_the_tilde_in_projects_txt_means_the_home_folder(tmp_path, helper_folder, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "code" / "recipe-box").mkdir(parents=True)
    (helper_folder / "projects.txt").write_text("~/code\n")

    assert find_project("recipe box", helper_folder) == tmp_path / "code" / "recipe-box"


def test_a_folder_of_an_unknown_user_is_skipped(projects, helper_folder):
    projects_file = helper_folder / "projects.txt"
    projects_file.write_text(f"~made-up-user\n{projects['work']}\n")

    assert find_project("makeMyTaxes", helper_folder) == projects["work"] / "makeMyTaxes"


def test_a_projects_file_that_is_not_utf_8_is_a_session_error(helper_folder):
    (helper_folder / "projects.txt").write_bytes(b"/made-up/caf\xe9\n")

    with pytest.raises(SessionError) as error_info:
        find_project("anything", helper_folder)

    assert str(error_info.value) == (
        "I cannot read projects.txt in the helper folder. Save it as UTF-8 text."
    )


@pytest.mark.parametrize("content", [None, "", "# only a comment\n\n"])
def test_without_project_folders_the_message_says_where_to_add_them(content, helper_folder):
    if content is not None:
        (helper_folder / "projects.txt").write_text(content)

    with pytest.raises(NoProjectFolders) as error_info:
        find_project("anything", helper_folder)

    assert str(error_info.value) == (
        "I do not know your project folders yet. Add them to projects.txt in the helper folder."
    )


def test_open_starts_remote_control_in_the_project_folder(
    projects, helper_folder, fake_claude, staying_alive, monkeypatch
):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "made-up-token")
    monkeypatch.setenv("PULSE_SOURCE", "alsa_input.made-up-mic")
    monkeypatch.setenv("PULSE_SINK", "alsa_output.made-up-headset")

    assert open_session("make my taxes", helper_folder, fake_claude) == "makeMyTaxes"

    start = _wait_for_report(staying_alive)
    assert start["arguments"] == ["remote-control", "--name", "makeMyTaxes"]
    assert start["folder"] == str((projects["work"] / "makeMyTaxes").resolve())
    assert "ANTHROPIC_API_KEY" not in start["environment"]
    assert "ANTHROPIC_AUTH_TOKEN" not in start["environment"]
    assert "PULSE_SOURCE" not in start["environment"]
    assert "PULSE_SINK" not in start["environment"]
    pid = int((helper_folder / "sessions" / "makeMyTaxes.pid").read_text())
    assert os.getpgid(pid) == pid, "the session must not end with Jarvia"
    assert (helper_folder / "sessions" / "makeMyTaxes.log").exists()


def test_open_with_a_model_and_an_effort_passes_them_in_a_settings_file(
    projects, helper_folder, fake_claude, staying_alive
):
    open_session("make my taxes", helper_folder, fake_claude, BrainChoice("sonnet", "high"))

    settings_file = helper_folder / "sessions" / "makeMyTaxes.settings.json"
    start = _wait_for_report(staying_alive)
    assert start["arguments"] == [
        "remote-control",
        "--name",
        "makeMyTaxes",
        "--settings",
        str(settings_file),
    ]
    assert json.loads(settings_file.read_text()) == {"model": "sonnet", "effortLevel": "high"}


def test_open_without_a_choice_removes_an_old_settings_file(
    projects, helper_folder, fake_claude, staying_alive
):
    settings_file = helper_folder / "sessions" / "makeMyTaxes.settings.json"
    settings_file.parent.mkdir()
    settings_file.write_text('{"model": "opus"}\n')

    open_session("makeMyTaxes", helper_folder, fake_claude, BrainChoice())

    start = _wait_for_report(staying_alive)
    assert start["arguments"] == ["remote-control", "--name", "makeMyTaxes"]
    assert not settings_file.exists()


@pytest.mark.parametrize(
    "choice", [BrainChoice("-rm", ""), BrainChoice("sonnet", "max"), BrainChoice("", "hardest")]
)
def test_open_refuses_a_model_or_an_effort_and_starts_nothing(
    choice, projects, helper_folder, fake_claude, staying_alive
):
    with pytest.raises(RefusedChoice):
        open_session("makeMyTaxes", helper_folder, fake_claude, choice)

    assert not (helper_folder / "sessions").exists()
    assert not staying_alive.exists()


def test_open_writes_the_output_of_the_session_to_its_log(
    projects, helper_folder, fake_claude, staying_alive
):
    open_session("recipe box", helper_folder, fake_claude)

    log = helper_folder / "sessions" / "recipe-box.log"
    _wait_until(lambda: "00000000-0000-4000-8000-000000000001" in log.read_text())


def test_a_running_session_is_not_started_again(
    projects, helper_folder, fake_claude, staying_alive
):
    open_session("makeMyTaxes", helper_folder, fake_claude)
    _wait_for_report(staying_alive)

    with pytest.raises(SessionAlreadyRunning) as error_info:
        open_session("make my taxes", helper_folder, fake_claude)

    assert str(error_info.value) == "makeMyTaxes"
    assert len(staying_alive.read_text().splitlines()) == 1


def _claude_that_ends_at_once(folder, shell_line):
    command = folder / "ending-claude"
    command.write_text(f"#!/bin/sh\n{shell_line}\n")
    command.chmod(0o755)
    return str(command)


def test_open_of_a_session_that_ends_at_once_gives_the_reason_and_keeps_the_log(
    projects, helper_folder, tmp_path
):
    command = _claude_that_ends_at_once(
        tmp_path, "echo 'made-up start'; echo 'Made-up trust problem' >&2; exit 1"
    )

    with pytest.raises(SessionEndedAtOnce) as error_info:
        open_session("make my taxes", helper_folder, command)

    assert str(error_info.value) == (
        "The session in makeMyTaxes ended at once: Made-up trust problem"
    )
    assert running_sessions(helper_folder) == []
    sessions = helper_folder / "sessions"
    assert not (sessions / "makeMyTaxes.pid").exists()
    assert "Made-up trust problem" in (sessions / "makeMyTaxes.log").read_text()


def test_the_reason_never_comes_from_an_earlier_start(projects, helper_folder, tmp_path):
    (helper_folder / "sessions").mkdir()
    (helper_folder / "sessions" / "makeMyTaxes.log").write_text("old problem\n")
    command = _claude_that_ends_at_once(tmp_path, "exit 1")

    with pytest.raises(SessionEndedAtOnce) as error_info:
        open_session("makeMyTaxes", helper_folder, command)

    assert str(error_info.value) == "The session in makeMyTaxes ended at once: it gave no reason"


def test_open_of_an_unknown_project_starts_nothing(projects, helper_folder, fake_claude):
    with pytest.raises(ProjectNotFound):
        open_session("unknown", helper_folder, fake_claude)

    assert not (helper_folder / "sessions").exists()


def test_running_sessions_lists_the_live_ones_and_forgets_the_dead_ones(
    projects, helper_folder, fake_claude, staying_alive
):
    open_session("makeMyTaxes", helper_folder, fake_claude)
    sessions = helper_folder / "sessions"
    (sessions / "garden_planner.pid").write_text(str(_pid_of_a_finished_process()))
    (sessions / "garden_planner.log").write_text("old output")
    (sessions / "garden_planner.settings.json").write_text('{"model": "opus"}\n')

    assert running_sessions(helper_folder) == ["makeMyTaxes"]
    assert not (sessions / "garden_planner.pid").exists()
    assert not (sessions / "garden_planner.log").exists()
    assert not (sessions / "garden_planner.settings.json").exists()


def test_running_sessions_without_any_is_empty(helper_folder):
    assert running_sessions(helper_folder) == []


def test_stop_terminates_the_session_and_removes_its_pid_file(
    projects, helper_folder, fake_claude, staying_alive
):
    open_session("makeMyTaxes", helper_folder, fake_claude, BrainChoice("haiku", ""))
    _wait_for_report(staying_alive)
    pid_file = helper_folder / "sessions" / "makeMyTaxes.pid"
    pid = int(pid_file.read_text())

    assert stop_session("make my taxes", helper_folder) == "makeMyTaxes"

    _, status = os.waitpid(pid, 0)
    assert os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGTERM
    assert not pid_file.exists()
    assert not (helper_folder / "sessions" / "makeMyTaxes.settings.json").exists()


def test_stop_of_an_unknown_name_names_the_running_sessions(
    projects, helper_folder, fake_claude, staying_alive
):
    open_session("makeMyTaxes", helper_folder, fake_claude)

    with pytest.raises(UnknownSession) as error_info:
        stop_session("garden planner", helper_folder)

    assert "makeMyTaxes" in str(error_info.value)


def _pid_of_a_finished_process():
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid

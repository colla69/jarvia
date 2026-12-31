import os
import subprocess
from importlib import resources

import pytest

from jarvia.helper import HelperError, ensure_helper_folder, needs_survey


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "helper"


def git(folder, *arguments):
    command = ["git", "-C", str(folder), *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def test_a_new_folder_holds_the_template_files(folder):
    assert ensure_helper_folder(folder) is True

    created_files = {path.name for path in folder.iterdir()} - {".git"}
    assert created_files == {
        "CLAUDE.md",
        "logbook.md",
        "projects.txt",
        "allowed-actions.txt",
        ".gitignore",
        "routines",
    }
    assert (folder / ".gitignore").read_text() == "sessions/\nnotices/\nnotices.log\n"
    template = resources.files("jarvia") / "helper_template"
    for name in ["CLAUDE.md", "logbook.md", "projects.txt", "routines/README.md"]:
        assert (folder / name).read_text() == (template / name).read_text()


@pytest.mark.parametrize(
    ("system", "expected_actions"),
    [
        (
            "Linux",
            {
                "wpctl set-volume *",
                "wpctl set-mute *",
                "wpctl set-default *",
                "notify-send *",
                "gtk-launch *",
                "jarvia session *",
            },
        ),
        ("Darwin", {"osascript -e *", "open -a *", "jarvia session *"}),
        ("Made-up", {"jarvia session *"}),
    ],
)
def test_the_allowed_actions_depend_on_the_system(folder, monkeypatch, system, expected_actions):
    monkeypatch.setattr("jarvia.helper.platform.system", lambda: system)

    ensure_helper_folder(folder)

    lines = (folder / "allowed-actions.txt").read_text().splitlines()
    comments = [line for line in lines if line.startswith("#")]
    assert lines[: len(comments)] == comments
    assert "add a line" in " ".join(comments)
    assert "chaining" in " ".join(comments)
    actions = lines[len(comments) :]
    assert len(actions) == len(expected_actions)
    assert set(actions) == expected_actions
    assert git(folder, "status", "--porcelain") == ""


def test_the_template_has_the_content_a_new_helper_needs():
    template = resources.files("jarvia") / "helper_template"

    instructions = (template / "CLAUDE.md").read_text()
    assert instructions.startswith("# Jarvia's helper\n")
    assert instructions.endswith("## This machine\n\nNot surveyed yet.\n")
    # The guard refuses, but only these rules keep the helper from trying another way.
    for rule in [
        "It never gets a git remote.",
        "Change nothing outside this folder unless the action is in `allowed-actions.txt`.",
        "Never look for another way to do it.",
        "Never change `allowed-actions.txt` or anything under `.claude/`.",
        "Write one line in `logbook.md` for each change you make",
    ]:
        assert rule in instructions
    assert (template / "logbook.md").read_text().startswith("# Logbook\n")
    assert (template / "projects.txt").read_text() == (
        "# one folder per line that holds the owner's projects\n"
    )


def test_a_new_folder_has_one_commit_by_jarvia_and_no_remote(folder):
    ensure_helper_folder(folder)

    commits = git(folder, "log", "--format=%an <%ae>, %cn <%ce>: %s").splitlines()
    jarvia = "Jarvia <jarvia@localhost>"
    assert commits == [f"{jarvia}, {jarvia}: chore: create the helper"]
    assert git(folder, "status", "--porcelain") == ""
    assert git(folder, "remote") == ""


def test_the_git_settings_of_the_owner_do_not_matter(folder, tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".config" / "git").mkdir(parents=True)
    (home / ".config" / "git" / "ignore").write_text("CLAUDE.md\n")
    (home / ".gitconfig").write_text(
        "[commit]\ngpgsign = true\n[gpg]\nprogram = /made-up/gpg\n[user]\nname = Ada\n"
    )
    other_repository = tmp_path / "other"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Ada")
    monkeypatch.setenv("GIT_DIR", str(other_repository))

    ensure_helper_folder(folder)

    monkeypatch.delenv("GIT_DIR")
    assert not other_repository.exists()
    assert git(folder, "log", "--format=%an") == "Jarvia\n"
    assert "CLAUDE.md" in git(folder, "ls-files").splitlines()


def test_the_helper_can_commit_its_notes_whatever_the_git_settings_of_the_owner(
    folder, tmp_path, monkeypatch
):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text(
        "[commit]\ngpgsign = true\n[gpg]\nprogram = /made-up/gpg\n[user]\nuseConfigOnly = true\n"
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    ensure_helper_folder(folder)
    (folder / "logbook.md").write_text("made up\n")

    git(folder, "add", "logbook.md")
    git(folder, "commit", "-m", "docs: survey this machine")

    assert git(folder, "log", "-1", "--format=%an <%ae>") == "Jarvia <jarvia@localhost>\n"


def test_creates_the_parent_folders_too(tmp_path):
    folder = tmp_path / "made" / "up"

    assert ensure_helper_folder(folder) is True
    assert (folder / "CLAUDE.md").is_file()


def test_an_existing_folder_is_left_alone(folder):
    folder.mkdir()
    (folder / "CLAUDE.md").write_text("mine")

    assert ensure_helper_folder(folder) is False

    assert [path.name for path in folder.iterdir()] == ["CLAUDE.md"]
    assert (folder / "CLAUDE.md").read_text() == "mine"


def test_an_existing_empty_folder_stays_empty(folder):
    folder.mkdir()

    assert ensure_helper_folder(folder) is False

    assert list(folder.iterdir()) == []


def test_a_file_in_the_place_of_the_folder_is_an_error_and_stays(folder):
    folder.write_text("mine")

    with pytest.raises(HelperError) as error_info:
        ensure_helper_folder(folder)

    assert str(folder) in str(error_info.value)
    assert folder.read_text() == "mine"


def test_a_missing_git_is_an_error_and_leaves_no_folder(folder, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    with pytest.raises(HelperError) as error_info:
        ensure_helper_folder(folder)

    assert str(folder) in str(error_info.value)
    assert "git" in str(error_info.value)
    assert not folder.exists()


def test_a_failing_git_is_an_error_and_leaves_no_folder(folder, tmp_path, monkeypatch):
    command_folder = tmp_path / "bin"
    command_folder.mkdir()
    failing_git = command_folder / "git"
    failing_git.write_text('#!/bin/sh\necho "the disk is full" >&2\nexit 1\n')
    failing_git.chmod(0o755)
    monkeypatch.setenv("PATH", str(command_folder), prepend=os.pathsep)

    with pytest.raises(HelperError) as error_info:
        ensure_helper_folder(folder)

    assert str(folder) in str(error_info.value)
    assert "the disk is full" in str(error_info.value)
    assert not folder.exists()


def test_ctrl_c_leaves_no_half_made_folder(folder, monkeypatch):
    def interrupted_run(*args, **kwargs):
        assert (folder / "CLAUDE.md").exists()
        raise KeyboardInterrupt

    monkeypatch.setattr("jarvia.helper.subprocess.run", interrupted_run)

    with pytest.raises(KeyboardInterrupt):
        ensure_helper_folder(folder)

    assert not folder.exists()


def test_a_new_helper_needs_the_survey(folder):
    ensure_helper_folder(folder)

    assert needs_survey(folder)


def test_a_surveyed_helper_does_not_need_the_survey(folder):
    ensure_helper_folder(folder)
    notes = folder / "CLAUDE.md"
    notes.write_text(notes.read_text().replace("Not surveyed yet.", "- System: made up"))

    assert not needs_survey(folder)


def test_only_a_whole_line_asks_for_the_survey(folder):
    folder.mkdir()
    (folder / "CLAUDE.md").write_text("A new helper says `Not surveyed yet.` here.\n")

    assert not needs_survey(folder)


def test_a_folder_without_instructions_does_not_need_the_survey(folder):
    folder.mkdir()

    assert not needs_survey(folder)


def test_instructions_that_are_not_utf_8_do_not_stop_the_start(folder):
    folder.mkdir()
    (folder / "CLAUDE.md").write_bytes(b"caf\xe9\n")

    assert not needs_survey(folder)

import os
import re
import shutil
import subprocess
import tomllib
from importlib import resources
from pathlib import Path

import pytest

from jarvia.config import load_config
from jarvia.helper import HelperError, ensure_helper_folder, helper_folder, needs_survey
from jarvia.settings._example import example_config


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
        "blocked-actions.txt",
        "config.toml",
        ".gitignore",
        ".jarvia",
        "routines",
    }
    assert (folder / ".gitignore").read_text().splitlines() == [
        "sessions/",
        "notices/",
        "notices.log",
        "waits/",
        "board/",
        ".jarvia/",
        "install/",
        "library-index.json",
        "library-index.json.new",
        "converted-books/",
        "mail-drafts/",
        "threads/",
    ]
    template = resources.files("jarvia") / "helper_template"
    for name in ["CLAUDE.md", "logbook.md", "projects.txt", "routines/README.md"]:
        assert (folder / name).read_text() == (template / name).read_text()


def test_the_blocked_actions_of_a_new_helper_only_explain_themselves(folder):
    ensure_helper_folder(folder)

    lines = (folder / "blocked-actions.txt").read_text().splitlines()
    assert all(line.startswith("# ") for line in lines)
    assert "add a line" in " ".join(lines)
    assert "yes" not in " ".join(lines)


def test_a_new_helper_has_no_allowed_actions_file(folder):
    ensure_helper_folder(folder)

    assert not (folder / "allowed-actions.txt").exists()


@pytest.mark.parametrize("file_of_jarvia", ["allowed-actions.txt", "blocked-actions.txt"])
def test_an_older_helper_loses_the_files_of_the_yes(folder, file_of_jarvia):
    folder.mkdir()
    (folder / file_of_jarvia).write_text("# made up\n")
    (folder / ".jarvia").mkdir()
    (folder / ".jarvia" / "pending.json").write_text("{}")
    (folder / ".jarvia" / "last-utterance.json").write_text('{"text": "made up"}')
    (folder / ".jarvia" / "refused.log").write_text("made up\n")

    assert ensure_helper_folder(folder) is False

    assert sorted(path.name for path in (folder / ".jarvia").iterdir()) == [
        ".gitignore",
        "refused.log",
    ]


def test_an_older_helper_keeps_its_allowed_actions_file(folder):
    ensure_helper_folder(folder)
    (folder / "allowed-actions.txt").write_text("notify-send *\n")

    ensure_helper_folder(folder)

    assert (folder / "allowed-actions.txt").read_text() == "notify-send *\n"


def test_the_settings_file_of_a_new_helper_shows_every_default(folder, tmp_path):
    ensure_helper_folder(folder)
    settings_file = folder / "config.toml"
    defaults = load_config(tmp_path / "missing.toml")
    assert load_config(settings_file) == defaults
    settings_text = settings_file.read_text()

    uncommented_text = re.sub(r"^#(?=\w)", "", settings_text, flags=re.MULTILINE)
    settings_file.write_text(uncommented_text)

    assert load_config(settings_file) == defaults
    assert tomllib.loads(uncommented_text) == tomllib.loads(example_config())


def test_an_older_helper_without_a_settings_file_stays_without_one(folder):
    ensure_helper_folder(folder)
    (folder / "config.toml").unlink()

    assert ensure_helper_folder(folder) is False

    assert not (folder / "config.toml").exists()


@pytest.mark.parametrize("value", [None, ""])
def test_the_helper_folder_is_in_the_home_folder(made_up_home, monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("JARVIA_HOME", value)

    assert helper_folder() == made_up_home / "jarvia-helper"


def test_the_variable_moves_the_helper_folder(made_up_home, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", "/made-up/helper")
    assert helper_folder() == Path("/made-up/helper")

    monkeypatch.setenv("JARVIA_HOME", "~/other-helper")
    assert helper_folder() == made_up_home / "other-helper"


@pytest.mark.parametrize("value", ["helper", "./helper", "~nobody-made-up/helper"])
def test_a_helper_folder_that_is_not_absolute_is_an_error_that_names_the_variable(
    monkeypatch, value
):
    monkeypatch.setenv("JARVIA_HOME", value)

    with pytest.raises(HelperError, match="JARVIA_HOME"):
        helper_folder()


def test_an_older_helper_gets_only_what_it_lacks(folder):
    ensure_helper_folder(folder)
    template_text = (folder / "blocked-actions.txt").read_text()
    (folder / "blocked-actions.txt").unlink()
    shutil.rmtree(folder / ".jarvia")
    (folder / "routines" / "README.md").unlink()
    (folder / "allowed-actions.txt").write_text("notify-send *\n")
    (folder / ".gitignore").write_text("sessions/\n")

    assert ensure_helper_folder(folder) is False

    assert (folder / "blocked-actions.txt").read_text() == template_text
    assert (folder / ".jarvia").is_dir()
    assert not (folder / "routines" / "README.md").exists()
    assert (folder / "allowed-actions.txt").read_text() == "notify-send *\n"
    assert (folder / ".gitignore").read_text() == "sessions/\ninstall/\n"


@pytest.mark.parametrize(
    ("old_text", "new_text"),
    [("mine", "mine\ninstall/\n"), ("install/\nmine\n", "install/\nmine\n"), ("", "install/\n")],
)
def test_an_older_helper_ignores_the_installed_copy_once(folder, old_text, new_text):
    ensure_helper_folder(folder)
    (folder / ".gitignore").write_text(old_text)

    ensure_helper_folder(folder)
    ensure_helper_folder(folder)

    assert (folder / ".gitignore").read_text() == new_text


def test_the_blocked_actions_of_the_owner_stay(folder):
    ensure_helper_folder(folder)
    (folder / "blocked-actions.txt").write_text("made-up *\n")

    ensure_helper_folder(folder)

    assert (folder / "blocked-actions.txt").read_text() == "made-up *\n"


def test_an_older_helper_that_cannot_be_updated_is_an_error(folder):
    ensure_helper_folder(folder)
    shutil.rmtree(folder / ".jarvia")
    (folder / ".jarvia").write_text("a file in the place of the folder")

    with pytest.raises(HelperError) as error_info:
        ensure_helper_folder(folder)

    assert str(folder) in str(error_info.value)


def test_the_template_has_the_content_a_new_helper_needs():
    template = resources.files("jarvia") / "helper_template"

    instructions = (template / "CLAUDE.md").read_text()
    assert instructions.startswith("# Jarvia's helper\n")
    assert instructions.endswith("## This machine\n\nNot surveyed yet.\n")
    # The guard refuses, but only these rules keep the helper from trying another way.
    for rule in [
        "It never gets a git remote.",
        "Before you run a command, check it: is it what the owner asked for, and nothing more?",
        "When the guard refuses an action, tell the owner in one sentence what you wanted to do"
        " and why it was refused. Do not reach the same result another way.",
        "Read anything in `install/`. It is the installed Jarvia, with the code that runs under"
        " `install/current`. Never change it. Jarvia updates it itself.",
        "Change a setting with `jarvia settings`, because it checks the value.",
        "A skill that only this machine needs goes in `.claude/skills/` of this folder."
        " You may write it yourself.",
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


def template_rules():
    template_text = (resources.files("jarvia") / "helper_template" / "CLAUDE.md").read_text()
    return template_text[: template_text.index("## This machine\n")]


def write_old_rules(folder, notes="## This machine\n\nNot surveyed yet.\n"):
    old_text = template_rules().replace("one line", "two lines") + notes
    (folder / "CLAUDE.md").write_bytes(old_text.encode("utf-8"))
    git(folder, "commit", "--all", "--message", "an older template")


def commit_subjects(folder):
    return git(folder, "log", "--format=%s").splitlines()


def test_an_older_helper_gets_the_rules_of_the_template(folder):
    ensure_helper_folder(folder)
    write_old_rules(folder)

    ensure_helper_folder(folder)

    template = resources.files("jarvia") / "helper_template" / "CLAUDE.md"
    assert (folder / "CLAUDE.md").read_text() == template.read_text()
    assert commit_subjects(folder)[0] == "Refresh the rules from the template"
    assert git(folder, "status", "--porcelain") == ""


def test_the_notes_on_the_machine_stay_byte_for_byte(folder):
    ensure_helper_folder(folder)
    notes = "## This machine\n\n- System: made-up Linux\n- Owner café: Zoë\n\n"
    write_old_rules(folder, notes)

    ensure_helper_folder(folder)

    assert (folder / "CLAUDE.md").read_bytes() == (template_rules() + notes).encode("utf-8")


def test_a_surveyed_helper_stays_surveyed_after_the_refresh(folder):
    ensure_helper_folder(folder)
    write_old_rules(folder, "## This machine\n\n- System: made up\n")

    ensure_helper_folder(folder)

    assert (folder / "CLAUDE.md").read_text().startswith(template_rules())
    assert not needs_survey(folder)


def test_rules_that_are_current_are_not_written_and_not_committed(folder):
    ensure_helper_folder(folder)
    instructions = folder / "CLAUDE.md"
    os.utime(instructions, ns=(1_000_000_000, 1_000_000_000))

    ensure_helper_folder(folder)

    assert instructions.stat().st_mtime_ns == 1_000_000_000
    assert commit_subjects(folder) == ["chore: create the helper"]


def test_the_refresh_is_one_commit_of_the_instructions_only(folder):
    ensure_helper_folder(folder)
    write_old_rules(folder)
    (folder / "logbook.md").write_text("a change the helper did not commit\n")

    ensure_helper_folder(folder)

    assert commit_subjects(folder)[0] == "Refresh the rules from the template"
    assert git(folder, "show", "--name-only", "--format=", "HEAD").split() == ["CLAUDE.md"]
    assert git(folder, "log", "-1", "--format=%an <%ae>") == "Jarvia <jarvia@localhost>\n"
    assert git(folder, "status", "--porcelain") == " M logbook.md\n"


def test_instructions_without_the_machine_heading_stay_as_they_are(folder, caplog):
    ensure_helper_folder(folder)
    own_text = "# My own rules\n\n## This machine, in short\n"
    (folder / "CLAUDE.md").write_text(own_text)

    ensure_helper_folder(folder)

    assert (folder / "CLAUDE.md").read_text() == own_text
    assert "helper_rules_not_refreshed" in caplog.text


def test_instructions_that_are_not_utf_8_stay_as_they_are(folder, caplog):
    ensure_helper_folder(folder)
    own_bytes = b"# Old\n\n## This machine\n\ncaf\xe9\n"
    (folder / "CLAUDE.md").write_bytes(own_bytes)

    ensure_helper_folder(folder)

    assert (folder / "CLAUDE.md").read_bytes() == own_bytes
    assert "helper_rules_not_refreshed" in caplog.text


def test_a_folder_that_jarvia_did_not_make_keeps_its_instructions(folder):
    folder.mkdir()
    own_text = "# My project\n\n## This machine\n\nmine\n"
    (folder / "CLAUDE.md").write_text(own_text)

    ensure_helper_folder(folder)

    assert (folder / "CLAUDE.md").read_text() == own_text


def test_a_failing_commit_leaves_the_new_rules_on_the_disk(folder, tmp_path, monkeypatch, caplog):
    ensure_helper_folder(folder)
    write_old_rules(folder)
    command_folder = tmp_path / "bin"
    command_folder.mkdir()
    failing_git = command_folder / "git"
    failing_git.write_text('#!/bin/sh\necho "the disk is full" >&2\nexit 1\n')
    failing_git.chmod(0o755)
    monkeypatch.setenv("PATH", str(command_folder), prepend=os.pathsep)

    ensure_helper_folder(folder)

    assert (folder / "CLAUDE.md").read_text().startswith(template_rules())
    assert not (folder / "CLAUDE.md.new").exists()
    assert "helper_rules_not_committed" in caplog.text


def test_a_new_folder_needs_no_refresh(folder):
    ensure_helper_folder(folder)
    ensure_helper_folder(folder)

    assert commit_subjects(folder) == ["chore: create the helper"]

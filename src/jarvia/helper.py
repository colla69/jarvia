"""Creates the private folder in which the helper session runs."""

import logging
import os
import shutil
import subprocess
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from jarvia.refusal_log import create_state_folder
from jarvia.settings._example import commented_example_config

HELPER_FOLDER_VARIABLE = "JARVIA_HOME"
DEFAULT_HELPER_FOLDER = "~/jarvia-helper"
CONFIG_NAME = "config.toml"
BLOCKED_ACTIONS_NAME = "blocked-actions.txt"
# An older helper has this file. It stays where it is, and nothing reads it any more.
_OLDER_ALLOWED_ACTIONS_NAME = "allowed-actions.txt"
_FILES_OF_THE_OLDER_YES = ("pending.json", "last-utterance.json")
# The installed copy of Jarvia, which `jarvia.update` looks after.
INSTALL_FOLDER_NAME = "install"

# The template holds this file without its dot. With the dot, git would apply it to the template.
GITIGNORE_TEMPLATE_NAME = "gitignore"

# The template's CLAUDE.md holds this line, and the `survey` skill replaces it with its notes.
NOT_SURVEYED_LINE = "Not surveyed yet."

# This line splits CLAUDE.md: the rules above it belong to Jarvia, the notes from it on belong to
# the helper and the owner.
MACHINE_HEADING = "## This machine"
INSTRUCTIONS_NAME = "CLAUDE.md"

logger = logging.getLogger(__name__)


class HelperError(Exception):
    """The helper folder cannot be used. The message names the problem and where it is."""


def helper_folder() -> Path:
    """The folder that holds everything of Jarvia. It does not have to exist yet."""
    setting = os.environ.get(HELPER_FOLDER_VARIABLE) or DEFAULT_HELPER_FOLDER
    # os.path.expanduser never raises for an unknown "~user", but Path.expanduser does.
    folder = os.path.expanduser(setting)
    # A relative path would mean another folder wherever the owner runs `jarvia`.
    if not os.path.isabs(folder):
        raise HelperError(f'{HELPER_FOLDER_VARIABLE} must start with "/" or "~/": "{folder}"')
    return Path(folder)


def ensure_helper_folder(folder: Path) -> bool:
    """Create the helper folder if it does not exist, and say whether it is new.

    An existing folder may be the owner's own project, so this never writes into it. Only a
    folder that Jarvia created before gets what a newer version of Jarvia needs.
    """
    # os.path.isdir never raises for a folder without access, but Path.is_dir can.
    if os.path.isdir(folder):
        _add_what_an_older_helper_lacks(folder)
        return False
    try:
        folder.mkdir(parents=True)
    except OSError as error:
        raise _creation_error(folder, error.strerror) from error
    try:
        _write_template_files(folder)
        create_state_folder(folder)
        _commit_everything(folder)
    except BaseException as error:
        # This includes Ctrl+C: the next start would take a half-made folder for a finished one.
        shutil.rmtree(folder, ignore_errors=True)
        if isinstance(error, OSError):
            raise _creation_error(folder, error.strerror) from error
        raise
    return True


def needs_survey(folder: Path) -> bool:
    """Say whether the helper in this folder still has to get to know its machine."""
    try:
        instructions = (folder / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return NOT_SURVEYED_LINE in instructions.splitlines()


def _add_what_an_older_helper_lacks(folder: Path) -> None:
    # Only a folder that Jarvia created has one of these files.
    files_of_jarvia = (_OLDER_ALLOWED_ACTIONS_NAME, BLOCKED_ACTIONS_NAME)
    made_by_jarvia = any(os.path.isfile(folder / name) for name in files_of_jarvia)
    if not made_by_jarvia:
        return
    try:
        state_folder = create_state_folder(folder)
        # The guard asks for no yes any more. The second file holds the owner's last words.
        for name in _FILES_OF_THE_OLDER_YES:
            (state_folder / name).unlink(missing_ok=True)
        blocked_actions = folder / BLOCKED_ACTIONS_NAME
        if not blocked_actions.exists():
            template = resources.files("jarvia") / "helper_template" / BLOCKED_ACTIONS_NAME
            blocked_actions.write_bytes(template.read_bytes())
        _ignore_installed_copy(folder / ".gitignore")
        _refresh_the_rules(folder)
    except OSError as error:
        raise HelperError(
            f"The helper folder {folder} cannot be updated: {error.strerror}"
        ) from error


def _refresh_the_rules(folder: Path) -> None:
    instructions = folder / INSTRUCTIONS_NAME
    try:
        current_text = instructions.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        logger.warning("helper_rules_not_refreshed: %s cannot be read: %s", instructions, error)
        return
    current_rules, notes = _split_at_machine_heading(current_text)
    if notes is None:
        logger.warning(
            "helper_rules_not_refreshed: %s has no line %r", instructions, MACHINE_HEADING
        )
        return
    template = resources.files("jarvia") / "helper_template" / INSTRUCTIONS_NAME
    template_rules, _ = _split_at_machine_heading(template.read_text(encoding="utf-8"))
    if current_rules == template_rules:
        return
    # A crash while writing leaves the old file whole, never half a file.
    temporary_file = folder / f"{INSTRUCTIONS_NAME}.new"
    temporary_file.write_bytes((template_rules + notes).encode("utf-8"))
    os.replace(temporary_file, instructions)
    _commit_the_instructions(folder)


def _split_at_machine_heading(text: str) -> tuple[str, str | None]:
    """Give the part before the line MACHINE_HEADING, and that line with all after it."""
    offset = 0
    for line in text.splitlines(keepends=True):
        if line.rstrip("\r\n") == MACHINE_HEADING:
            return text[:offset], text[offset:]
        offset += len(line)
    return text, None


def _commit_the_instructions(folder: Path) -> None:
    # The helper reads the file on the disk, so a failed commit only loses the history.
    try:
        _run_git(folder, "add", "--force", INSTRUCTIONS_NAME)
        # With a path, git commits only that path and leaves the other changes of the helper alone.
        _run_git(
            folder,
            "commit",
            "--message",
            "Refresh the rules from the template",
            "--",
            INSTRUCTIONS_NAME,
        )
    except HelperError as error:
        logger.warning("helper_rules_not_committed: %s", error)


def _ignore_installed_copy(ignore_file: Path) -> None:
    ignored = ""
    if ignore_file.exists():
        ignored = ignore_file.read_text(encoding="utf-8", errors="replace")
    line = f"{INSTALL_FOLDER_NAME}/"
    if line in ignored.splitlines():
        return
    line_break = "\n" if ignored and not ignored.endswith("\n") else ""
    with ignore_file.open("a", encoding="utf-8") as opened_file:
        opened_file.write(f"{line_break}{line}\n")


def _write_template_files(folder: Path) -> None:
    _copy_files(resources.files("jarvia") / "helper_template", folder)
    (folder / GITIGNORE_TEMPLATE_NAME).rename(folder / ".gitignore")
    # The template holds only the introduction, so a new setting cannot be missing here.
    with (folder / CONFIG_NAME).open("a", encoding="utf-8") as config_file:
        config_file.write(commented_example_config())


def _copy_files(source: Traversable, target: Path) -> None:
    for entry in source.iterdir():
        if entry.is_dir():
            (target / entry.name).mkdir()
            _copy_files(entry, target / entry.name)
        else:
            (target / entry.name).write_bytes(entry.read_bytes())


def _commit_everything(folder: Path) -> None:
    _run_git(folder, "init")
    # Kept in the repository, so the helper can commit its notes on a machine where git has no
    # name for the owner, or where each commit asks for a passphrase to sign it.
    _run_git(folder, "config", "user.name", "Jarvia")
    _run_git(folder, "config", "user.email", "jarvia@localhost")
    _run_git(folder, "config", "commit.gpgsign", "false")
    # --force, because the owner's own ignore file still applies and may name CLAUDE.md.
    _run_git(folder, "add", "--force", ".")
    _run_git(folder, "commit", "--message", "chore: create the helper")


def _run_git(folder: Path, *arguments: str) -> None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(folder), *arguments],
            env=environment_without_git_settings(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
        )
    except OSError as error:
        raise _creation_error(folder, f"git cannot be started: {error.strerror}") from error
    if completed.returncode != 0:
        raise _creation_error(folder, f"git {arguments[0]} failed: {completed.stderr.strip()}")


def environment_without_git_settings() -> dict[str, str]:
    """Keep the owner's git settings out, such as signed commits, hooks or a GIT_DIR."""
    environment = {
        name: setting for name, setting in os.environ.items() if not name.startswith("GIT_")
    }
    environment["GIT_CONFIG_GLOBAL"] = os.devnull
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    return environment


def _creation_error(folder: Path, problem: str | None) -> HelperError:
    return HelperError(f"The helper folder {folder} cannot be created: {problem}")

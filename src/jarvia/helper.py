"""Creates the private folder in which the helper session runs."""

import os
import platform
import shutil
import subprocess
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from jarvia.guard import ALLOWED_ACTIONS_NAME

DEFAULT_HELPER_FOLDER = "~/jarvia-helper"

# The template holds this file without its dot. With the dot, git would apply it to the template.
GITIGNORE_TEMPLATE_NAME = "gitignore"

# The template's CLAUDE.md holds this line, and the `survey` skill replaces it with its notes.
NOT_SURVEYED_LINE = "Not surveyed yet."

# What a new helper may do in addition to the template's list, by the name of the system.
_ALLOWED_ACTIONS_BY_SYSTEM = {
    "Linux": (
        "wpctl set-volume *",
        "wpctl set-mute *",
        "wpctl set-default *",
        "notify-send *",
        "gtk-launch *",
    ),
    "Darwin": ("osascript -e *", "open -a *"),
}


class HelperError(Exception):
    """The helper folder cannot be created. The message names the folder and the problem."""


def ensure_helper_folder(folder: Path) -> bool:
    """Create the helper folder if it does not exist, and say whether it is new.

    An existing folder may be the owner's own project, so this never writes into it.
    """
    # os.path.isdir never raises for a folder without access, but Path.is_dir can.
    if os.path.isdir(folder):
        return False
    try:
        folder.mkdir(parents=True)
    except OSError as error:
        raise _creation_error(folder, error.strerror) from error
    try:
        _write_template_files(folder)
        _add_allowed_actions_of_this_system(folder)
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


def _write_template_files(folder: Path) -> None:
    _copy_files(resources.files("jarvia") / "helper_template", folder)
    (folder / GITIGNORE_TEMPLATE_NAME).rename(folder / ".gitignore")


def _copy_files(source: Traversable, target: Path) -> None:
    for entry in source.iterdir():
        if entry.is_dir():
            (target / entry.name).mkdir()
            _copy_files(entry, target / entry.name)
        else:
            (target / entry.name).write_bytes(entry.read_bytes())


def _add_allowed_actions_of_this_system(folder: Path) -> None:
    actions = _ALLOWED_ACTIONS_BY_SYSTEM.get(platform.system(), ())
    with (folder / ALLOWED_ACTIONS_NAME).open("a", encoding="utf-8") as actions_file:
        actions_file.writelines(f"{action}\n" for action in actions)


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
            env=_environment_without_git_settings(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
        )
    except OSError as error:
        raise _creation_error(folder, f"git cannot be started: {error.strerror}") from error
    if completed.returncode != 0:
        raise _creation_error(folder, f"git {arguments[0]} failed: {completed.stderr.strip()}")


def _environment_without_git_settings() -> dict[str, str]:
    """Keep the owner's git settings out, such as signed commits, hooks or a GIT_DIR."""
    environment = {
        name: setting for name, setting in os.environ.items() if not name.startswith("GIT_")
    }
    environment["GIT_CONFIG_GLOBAL"] = os.devnull
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    return environment


def _creation_error(folder: Path, problem: str | None) -> HelperError:
    return HelperError(f"The helper folder {folder} cannot be created: {problem}")

"""Gets the newest commit and installs it into a version folder of its own.

Nothing here touches `current`, so the running Jarvia is safe until the switch.
"""

import os
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Callable
from pathlib import Path

from jarvia.helper import environment_without_git_settings
from jarvia.update import BuildFailed, UpdateError
from jarvia.update.layout import VERSION_NAME_LENGTH, Layout
from jarvia.voice.engine_build import EngineBuildFailed, built_wheel, install_wheel

RunCommand = Callable[[list[str]], subprocess.CompletedProcess[str]]

LONGEST_COMMAND_SECONDS = 15 * 60
# The owner hears no more of the new subject lines than this.
MOST_SUBJECT_LINES = 3

# Where the fetched branch is kept in `source/`, whatever the branch is called.
_NEWEST_REF = "refs/jarvia/newest"
# These would make the new version load code from somewhere else.
_PYTHON_VARIABLES = ("PYTHONPATH", "PYTHONHOME")


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run git, pip or the new version, without the owner's git settings and logins."""
    environment = environment_without_git_settings()
    for name in _PYTHON_VARIABLES:
        environment.pop(name, None)
    # git asks nobody for a password: not in the terminal, and not in a window.
    environment["GIT_TERMINAL_PROMPT"] = "0"
    environment["GIT_ASKPASS"] = ""
    return subprocess.run(
        command,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=LONGEST_COMMAND_SECONDS,
        check=False,
    )


class Builder:
    """Builds versions from one branch of one repository.

    Example:
        builder = Builder(
            installed_layout(), "https://example.com/jarvia.git", "dev", Path("~/jarvia/wheels")
        )
        name = builder.build_newest()
    """

    def __init__(
        self,
        layout: Layout,
        repository: str,
        branch: str,
        wheels_folder: Path,
        run_command: RunCommand = run_command,
    ) -> None:
        self._layout = layout
        self._repository = repository
        self._branch = branch
        # A speech-to-text package that the owner built here goes into each new version.
        self._wheels_folder = wheels_folder
        self._run_command = run_command

    def build_newest(self) -> str:
        """Return the name of the newest version, after building it if it is not there yet.

        Raise `BuildFailed` when it cannot be built or does not pass its self-check, and another
        `UpdateError` when it cannot be fetched or failed before.
        """
        commit = self._fetch()
        name = commit[:VERSION_NAME_LENGTH]
        self._layout.record_newest(name)
        if name in self._layout.failed_names():
            raise UpdateError(f"The newest version {name} failed before, so I leave it out.")
        if not self._layout.is_built(name):
            self._build(commit, name)
        return name

    def new_subject_lines(self, old_name: str, new_name: str) -> list[str]:
        """The first lines of all commits that the old version lacks, the newest first."""
        log = self._run(
            [
                *self._git("log"),
                # The title of a merge says only which branch it was.
                "--no-merges",
                "--format=%s",
                f"{old_name}..{new_name}",
            ]
        )
        # The old commit is unknown when the owner chose another repository. That is no failure.
        return log.stdout.splitlines() if log.returncode == 0 else []

    def _fetch(self) -> str:
        source = self._layout.source
        self._layout.versions.mkdir(parents=True, exist_ok=True)
        self._run_checked(["git", "init", "--quiet", "--bare", str(source)], "git init")
        # The address stands in the command, so a changed setting counts at once.
        refspec = f"+refs/heads/{self._branch}:{_NEWEST_REF}"
        self._run_checked(
            [*self._git("fetch"), "--quiet", "--no-tags", "--", self._repository, refspec],
            "git fetch",
        )
        return self._run_checked([*self._git("rev-parse"), _NEWEST_REF], "git rev-parse").strip()

    def _build(self, commit: str, name: str) -> None:
        folder = self._layout.version_folder(name)
        # Without its marker, a folder is what an interrupted build left behind.
        shutil.rmtree(folder, ignore_errors=True)
        try:
            self._export(commit, folder)
            self._install(folder)
            self._check(folder, name)
            self._layout.built_marker(name).write_text(f"{commit}\n", encoding="utf-8")
        except UpdateError as error:
            shutil.rmtree(folder, ignore_errors=True)
            raise BuildFailed(str(error), name) from error
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def _export(self, commit: str, folder: Path) -> None:
        folder.mkdir()
        archive = folder / "source.tar"
        self._run_checked(
            [*self._git("archive"), "--format=tar", f"--output={archive}", commit], "git archive"
        )
        with tarfile.open(archive) as files:
            files.extractall(folder, filter="data")
        archive.unlink()

    def _install(self, folder: Path) -> None:
        venv = folder / "venv"
        # -P: Python must not load a module from the folder in which the owner or the helper
        # happens to be.
        self._run_checked(
            [sys.executable, "-P", "-m", "venv", str(venv)], "Creating the Python environment"
        )
        python = str(venv / "bin" / "python")
        pip = [python, "-P", "-m", "pip"]
        self._run_checked(
            [*pip, "install", "--quiet", "--disable-pip-version-check", str(folder)], "pip install"
        )
        wheel = built_wheel(self._wheels_folder)
        if wheel is None:
            return
        try:
            install_wheel(python, wheel, self._run)
        except EngineBuildFailed as error:
            raise UpdateError(
                f"Installing the built speech-to-text engine failed: {error}"
            ) from error

    def _check(self, folder: Path, name: str) -> None:
        completed = self._run([str(folder / "venv" / "bin" / "jarvia"), "selfcheck"])
        if completed.returncode != 0:
            self._layout.add_failed(name)
            raise UpdateError(
                f"The new version {name} did not pass its self-check: {_problem(completed)}"
            )

    def _git(self, subcommand: str) -> list[str]:
        return ["git", "-C", str(self._layout.source), subcommand]

    def _run_checked(self, command: list[str], step: str) -> str:
        completed = self._run(command)
        if completed.returncode != 0:
            raise UpdateError(f"{step} failed: {_problem(completed)}")
        return completed.stdout

    def _run(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        program = os.path.basename(command[0])
        try:
            return self._run_command(command)
        except subprocess.TimeoutExpired as error:
            raise UpdateError(f"{program} took too long, so I stopped it.") from error
        except OSError as error:
            raise UpdateError(f"{program} cannot be started: {error.strerror}") from error


def _problem(completed: subprocess.CompletedProcess[str]) -> str:
    """The last line of the output, where git, pip and Python put the reason."""
    lines = (completed.stderr.strip() or completed.stdout.strip()).splitlines()
    return lines[-1].strip() if lines else f"code {completed.returncode}"

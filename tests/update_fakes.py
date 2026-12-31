"""A made-up repository to update from, and fakes for the service and the slow parts of a build."""

import subprocess
from pathlib import Path

from jarvia.autostart import AutostartStatus
from jarvia.update.builder import run_command


class FakeAutostart:
    """The service at login. It keeps what it was asked to do in `actions`."""

    def __init__(self):
        self.is_installed = False
        self.is_running = False
        self.actions = []

    def install(self):
        self.actions.append("install")

    def restart(self):
        self.actions.append("restart")

    def status(self):
        return AutostartStatus(self.is_installed, self.is_running)


class Remote:
    """A git repository in a folder, in the place of the one on GitHub."""

    def __init__(self, folder):
        self.folder = folder
        folder.mkdir()
        self._git("init", "--quiet", "--initial-branch=dev")

    def commit(self, subject):
        """Add a commit, and return the name of its version."""
        (self.folder / "jarvia.txt").write_text(subject)
        self._git("add", ".")
        self._git("commit", "--quiet", "--message", subject)
        return self._git("rev-parse", "HEAD")[:10]

    def _git(self, *arguments):
        identity = ["-c", "user.name=Ada", "-c", "user.email=ada@example.com"]
        command = ["git", "-C", str(self.folder), *identity, *arguments]
        completed = run_command(command)
        assert completed.returncode == 0, completed.stderr
        return completed.stdout


class FakeTools:
    """Runs git for real. Python, pip and the new Jarvia only leave the files they would."""

    def __init__(self):
        self.commands = []
        self.failing = {}

    def fail(self, step, problem):
        """Let "venv", "pip", "engine" or "selfcheck" fail with this text."""
        self.failing[step] = problem

    def steps(self):
        return [_step(command) for command in self.commands]

    def run(self, command):
        self.commands.append(command)
        step = _step(command)
        if step == "git":
            return run_command(command)
        if step in self.failing:
            return subprocess.CompletedProcess(command, 1, "", f"Traceback\n{self.failing[step]}\n")
        if step == "venv":
            (Path(command[-1]) / "bin").mkdir(parents=True)
        if step == "pip":
            add_fake_jarvia(Path(command[-1]))
        return subprocess.CompletedProcess(command, 0, "", "")


def add_fake_jarvia(version_folder):
    """A `jarvia` that says which version it is and what it was asked to do."""
    program = version_folder / "venv" / "bin" / "jarvia"
    program.parent.mkdir(parents=True, exist_ok=True)
    program.write_text(f'#!/bin/sh\necho "{version_folder.name} $*"\n')
    program.chmod(0o755)


def _step(command):
    if command[0] == "git":
        return "git"
    if command[-1] == "selfcheck":
        return "selfcheck"
    if command[-1].endswith(".whl"):
        return "engine"
    return "pip" if "pip" in command else "venv"

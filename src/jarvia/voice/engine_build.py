"""Builds the speech-to-text package on this machine and keeps it for later updates.

The ready-made pywhispercpp package needs a processor with AVX2. A package built here runs on
any processor. Each update makes a new Python environment, so the built package waits in the
wheels folder, and the update installs it again from there.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from jarvia.helper import helper_folder

WHEELS_FOLDER_NAME = "wheels"
PACKAGE_NAME = "pywhispercpp"

RunCommand = Callable[[list[str]], subprocess.CompletedProcess[str]]

_WHEEL_PATTERN = f"{PACKAGE_NAME}-*.whl"


class EngineBuildFailed(Exception):
    """A pip command for the engine failed. The message is one line for the owner."""


def wheels_folder() -> Path:
    """The folder of the built package, beside `models/` in the helper folder."""
    return helper_folder() / WHEELS_FOLDER_NAME


def built_wheel(wheels_folder: Path) -> Path | None:
    """The newest built package in the folder, or `None`."""
    wheels = _wheels_in(wheels_folder)
    return max(wheels, key=lambda wheel: wheel.stat().st_mtime) if wheels else None


def build_wheel(
    wheels_folder: Path, python: str, cores: int, use_graphics_card: bool, run: RunCommand
) -> Path:
    """Build the package into the folder, delete the older builds, and return the new one.

    Raise `EngineBuildFailed` when pip fails.

    Example:
        wheel = build_wheel(Path("~/jarvia/wheels"), sys.executable, 1, False, run_command)
    """
    wheels_folder.mkdir(parents=True, exist_ok=True)
    # The helper folder is a git repository, and a built package is too large for it.
    (wheels_folder / ".gitignore").write_text("*\n", encoding="utf-8")
    pip_wheel = [
        python,
        "-P",
        "-m",
        "pip",
        "wheel",
        "--no-deps",
        "--no-cache-dir",
        "--no-binary",
        PACKAGE_NAME,
        "--wheel-dir",
        str(wheels_folder),
        PACKAGE_NAME,
    ]
    # `env` puts the settings into the environment of the build, so one kind of `run` serves
    # every command, and a test sees the whole build in the command line.
    settings = [f"CMAKE_BUILD_PARALLEL_LEVEL={cores}"]
    if use_graphics_card:
        settings.append("GGML_VULKAN=1")
    command = ["env", *settings, *_core_limit(cores), *pip_wheel]
    _run_checked(command, run)
    newest = built_wheel(wheels_folder)
    if newest is None:
        raise EngineBuildFailed(f"pip left no {_WHEEL_PATTERN} file in {wheels_folder}.")
    for wheel in _wheels_in(wheels_folder):
        if wheel != newest:
            wheel.unlink()
    return newest


def install_wheel(python: str, wheel: Path, run: RunCommand) -> None:
    """Install the built package into the environment of `python`. Raise `EngineBuildFailed`."""
    command = [
        python,
        "-P",
        "-m",
        "pip",
        "install",
        "--force-reinstall",
        "--no-deps",
        "--no-index",
        str(wheel),
    ]
    _run_checked(command, run)


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a pip command, without a time limit: a build can take an hour."""
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def _core_limit(cores: int) -> list[str]:
    # The compiler starts more work than CMake asks for, and an old processor gets too hot.
    # `taskset` keeps the whole build on the first cores.
    if sys.platform != "linux" or cores >= (os.cpu_count() or 1):
        return []
    if shutil.which("taskset") is None:
        return []
    return ["taskset", "-c", f"0-{cores - 1}"]


def _wheels_in(wheels_folder: Path) -> list[Path]:
    return sorted(wheels_folder.glob(_WHEEL_PATTERN))


def _run_checked(command: list[str], run: RunCommand) -> None:
    completed = run(command)
    if completed.returncode != 0:
        raise EngineBuildFailed(f"pip failed: {_last_line(completed)}")


def _last_line(completed: subprocess.CompletedProcess[str]) -> str:
    lines = (completed.stderr.strip() or completed.stdout.strip()).splitlines()
    return lines[-1].strip() if lines else f"code {completed.returncode}"

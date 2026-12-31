"""No test here builds a package. Each pip command goes to a fake, which leaves the wheel file."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from jarvia.voice import engine_build
from jarvia.voice.engine_build import (
    EngineBuildFailed,
    build_wheel,
    built_wheel,
    install_wheel,
)

PYTHON = "/made/up/venv/bin/python"
NEW_WHEEL = "pywhispercpp-1.3.1-cp312-cp312-linux_x86_64.whl"
OLD_WHEEL = "pywhispercpp-1.3.0-cp312-cp312-linux_x86_64.whl"


class FakePip:
    """Keeps each command. A build leaves `NEW_WHEEL` in the wheels folder, unless it fails."""

    def __init__(self, failure=None):
        self.commands = []
        self.failure = failure

    def run(self, command):
        self.commands.append(command)
        if self.failure is not None:
            output = "Collecting pywhispercpp\n"
            return subprocess.CompletedProcess(command, 1, output, self.failure)
        if "wheel" in command:
            wheel_folder = Path(command[command.index("--wheel-dir") + 1])
            (wheel_folder / NEW_WHEEL).write_bytes(b"made up")
        return subprocess.CompletedProcess(command, 0, "", "")


@pytest.fixture
def machine(monkeypatch):
    """Pretends to be a Linux machine with eight cores, with or without `taskset`."""

    def pretend(has_taskset=True, system="linux"):
        monkeypatch.setattr(sys, "platform", system)
        monkeypatch.setattr(os, "cpu_count", lambda: 8)
        taskset = "/usr/bin/taskset" if has_taskset else None
        monkeypatch.setattr(
            shutil, "which", lambda name: taskset if name == "taskset" else f"/usr/bin/{name}"
        )

    return pretend


@pytest.fixture
def wheels(tmp_path):
    return tmp_path / "wheels"


def pip_wheel_command(wheels):
    return [
        PYTHON,
        "-P",
        "-m",
        "pip",
        "wheel",
        "--no-deps",
        "--no-cache-dir",
        "--no-binary",
        "pywhispercpp",
        "--wheel-dir",
        str(wheels),
        "pywhispercpp",
    ]


def test_one_core_builds_on_the_first_core_only(machine, wheels):
    machine()
    pip = FakePip()

    wheel = build_wheel(wheels, PYTHON, 1, False, pip.run)

    assert pip.commands == [
        ["env", "CMAKE_BUILD_PARALLEL_LEVEL=1", "taskset", "-c", "0-0", *pip_wheel_command(wheels)]
    ]
    assert wheel == wheels / NEW_WHEEL


def test_four_cores_with_the_graphics_card(machine, wheels):
    machine()
    pip = FakePip()

    build_wheel(wheels, PYTHON, 4, True, pip.run)

    assert pip.commands == [
        [
            "env",
            "CMAKE_BUILD_PARALLEL_LEVEL=4",
            "GGML_VULKAN=1",
            "taskset",
            "-c",
            "0-3",
            *pip_wheel_command(wheels),
        ]
    ]


@pytest.mark.parametrize(
    ("cores", "has_taskset", "system"),
    [(4, False, "linux"), (8, True, "linux"), (1, True, "darwin")],
    ids=["no taskset", "all cores", "macOS"],
)
def test_taskset_is_left_out_where_it_cannot_or_need_not_help(
    machine, wheels, cores, has_taskset, system
):
    machine(has_taskset=has_taskset, system=system)
    pip = FakePip()

    build_wheel(wheels, PYTHON, cores, False, pip.run)

    assert pip.commands == [
        ["env", f"CMAKE_BUILD_PARALLEL_LEVEL={cores}", *pip_wheel_command(wheels)]
    ]


def test_a_successful_build_deletes_the_older_wheels(machine, wheels):
    machine()
    wheels.mkdir()
    (wheels / OLD_WHEEL).write_bytes(b"old")

    build_wheel(wheels, PYTHON, 1, False, FakePip().run)

    assert sorted(path.name for path in wheels.glob("*.whl")) == [NEW_WHEEL]
    # The helper folder is a git repository, and the wheel must stay out of it.
    assert (wheels / ".gitignore").read_text() == "*\n"


def test_a_failed_build_keeps_the_older_wheels_and_says_the_last_line(machine, wheels):
    machine()
    wheels.mkdir()
    (wheels / OLD_WHEEL).write_bytes(b"old")
    pip = FakePip(failure="Building wheel\nerror: Vulkan headers not found\n")

    with pytest.raises(EngineBuildFailed) as error_info:
        build_wheel(wheels, PYTHON, 1, True, pip.run)

    assert str(error_info.value) == "pip failed: error: Vulkan headers not found"
    assert sorted(path.name for path in wheels.glob("*.whl")) == [OLD_WHEEL]


def test_no_wheel_in_the_folder(wheels):
    assert built_wheel(wheels) is None
    wheels.mkdir()
    (wheels / "something-else-1.0-py3-none-any.whl").write_bytes(b"other")
    assert built_wheel(wheels) is None


def test_one_wheel_in_the_folder(wheels):
    wheels.mkdir()
    (wheels / OLD_WHEEL).write_bytes(b"old")

    assert built_wheel(wheels) == wheels / OLD_WHEEL


def test_of_two_wheels_the_newest_counts(wheels):
    wheels.mkdir()
    (wheels / NEW_WHEEL).write_bytes(b"new")
    (wheels / OLD_WHEEL).write_bytes(b"old")
    os.utime(wheels / OLD_WHEEL, (1_000_000, 1_000_000))

    assert built_wheel(wheels) == wheels / NEW_WHEEL


def test_install_puts_the_wheel_into_the_environment_without_the_network(wheels):
    pip = FakePip()

    install_wheel(PYTHON, wheels / NEW_WHEEL, pip.run)

    assert pip.commands == [
        [
            PYTHON,
            "-P",
            "-m",
            "pip",
            "install",
            "--force-reinstall",
            "--no-deps",
            "--no-index",
            str(wheels / NEW_WHEEL),
        ]
    ]


def test_a_failed_install_says_the_last_line(wheels):
    pip = FakePip(failure="Processing\nERROR: not a supported wheel on this platform.\n")

    with pytest.raises(EngineBuildFailed, match="^pip failed: ERROR: not a supported wheel"):
        install_wheel(PYTHON, wheels / NEW_WHEEL, pip.run)


def test_the_wheels_folder_is_beside_the_models(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))

    assert engine_build.wheels_folder() == tmp_path / "wheels"

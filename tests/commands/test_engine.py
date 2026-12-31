import sys

import pytest

from jarvia.cli import main
from jarvia.voice import engine_build, whisper_processor
from jarvia.voice.engine_build import EngineBuildFailed

READY_MADE = "Wheel-Version: 1.0\nTag: cp312-cp312-manylinux_2_28_x86_64\n"
BUILT_HERE = "Wheel-Version: 1.0\nTag: cp312-cp312-linux_x86_64\n"
WHEEL_NAME = "pywhispercpp-1.3.0-cp312-cp312-linux_x86_64.whl"


@pytest.fixture
def helper(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path / "helper"))
    return tmp_path / "helper"


@pytest.fixture
def pip(monkeypatch, helper):
    """Fakes for the build and the install. `calls` keeps what was asked, in order."""

    class FakeBuild:
        calls = []
        failure = None

    def build(wheels_folder, python, cores, use_graphics_card, run):
        FakeBuild.calls.append(("build", wheels_folder, python, cores, use_graphics_card))
        if FakeBuild.failure:
            raise EngineBuildFailed(FakeBuild.failure)
        return wheels_folder / WHEEL_NAME

    def install(python, wheel, run):
        FakeBuild.calls.append(("install", python, wheel))

    monkeypatch.setattr(engine_build, "build_wheel", build)
    monkeypatch.setattr(engine_build, "install_wheel", install)
    return FakeBuild


def test_build_prints_both_lines_and_builds_then_installs(pip, helper, capsys):
    assert main(["engine", "build", "--cores", "3"]) == 0

    out = capsys.readouterr().out
    assert out.splitlines() == [
        "Building the speech-to-text engine on 3 core(s). This can take an hour.",
        "The speech-to-text engine is built. Restart Jarvia to use it.",
    ]
    wheels = helper / "wheels"
    assert pip.calls == [
        ("build", wheels, sys.executable, 3, False),
        ("install", sys.executable, wheels / WHEEL_NAME),
    ]


def test_build_uses_one_core_and_no_graphics_card_by_default(pip):
    main(["engine", "build"])

    assert pip.calls[0][3:] == (1, False)


def test_build_with_the_graphics_card(pip):
    main(["engine", "build", "--graphics-card"])

    assert pip.calls[0][4] is True


@pytest.mark.parametrize("cores", ["0", "-2", "many"])
def test_fewer_than_one_core_is_refused(pip, cores, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["engine", "build", "--cores", cores])

    assert exit_info.value.code == 2
    assert "--cores" in capsys.readouterr().err
    assert pip.calls == []


def test_a_failed_build_is_exit_code_1_without_the_header_hint(pip, capsys):
    pip.failure = "pip failed: error: no compiler"

    assert main(["engine", "build"]) == 1

    captured = capsys.readouterr()
    assert captured.err == "pip failed: error: no compiler\n"
    assert "built" not in captured.out.splitlines()[-1]
    assert [call[0] for call in pip.calls] == ["build"]


def test_a_failed_graphics_card_build_names_the_headers(pip, capsys):
    pip.failure = "pip failed: error: vulkan.h not found"

    assert main(["engine", "build", "--graphics-card"]) == 1

    assert capsys.readouterr().err.splitlines() == [
        "pip failed: error: vulkan.h not found",
        "The graphics card build needs the Vulkan and SPIR-V headers, "
        "for example the packages vulkan-headers and spirv-headers.",
    ]


def test_status_without_a_built_engine(helper, monkeypatch, capsys):
    monkeypatch.setattr(whisper_processor, "wheel_description", lambda: READY_MADE)

    assert main(["engine", "status"]) == 0

    assert capsys.readouterr().out == (
        "No built engine is kept. The installed engine is the ready-made one for Linux.\n"
    )


def test_status_with_a_built_engine(helper, monkeypatch, capsys):
    (helper / "wheels").mkdir(parents=True)
    (helper / "wheels" / WHEEL_NAME).write_bytes(b"made up")
    monkeypatch.setattr(whisper_processor, "wheel_description", lambda: BUILT_HERE)

    assert main(["engine", "status"]) == 0

    assert capsys.readouterr().out == (
        f"A built engine is kept: {WHEEL_NAME}. "
        "The installed engine is not the ready-made one for Linux.\n"
    )

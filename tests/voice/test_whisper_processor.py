import platform
import sys

import pytest

from jarvia.voice import whisper_processor
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.whisper_processor import ensure_processor_runs_whisper

READY_MADE = "Wheel-Version: 1.0\nTag: cp314-cp314-manylinux_2_28_x86_64\n"
BUILT_HERE = "Wheel-Version: 1.0\nTag: cp314-cp314-linux_x86_64\n"


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """Pretends to be another machine, with another build of the package."""

    def pretend(flags, wheel=READY_MADE, system="linux", processor="x86_64"):
        cpu_info_file = tmp_path / "cpuinfo"
        cpu_info_file.write_text(f"processor\t: 0\nflags\t\t: {flags}\n")
        monkeypatch.setattr(whisper_processor, "CPU_INFO_FILE", cpu_info_file)
        monkeypatch.setattr(whisper_processor, "wheel_description", lambda: wheel)
        monkeypatch.setattr(sys, "platform", system)
        monkeypatch.setattr(platform, "machine", lambda: processor)

    return pretend


def test_the_ready_made_package_is_refused_without_avx2(machine):
    machine(flags="fpu sse4_2 avx")

    with pytest.raises(TranscriberError) as refusal:
        ensure_processor_runs_whisper()

    message = str(refusal.value)
    assert "AVX2" in message
    assert 'Run "jarvia engine build" once on this machine.' in message
    assert "Add --graphics-card to use a graphics card." in message
    assert "pip install" not in message


@pytest.mark.parametrize(
    "other_machine",
    [
        {"flags": "fpu avx avx2"},
        {"flags": "fpu avx", "wheel": BUILT_HERE},
        {"flags": "", "processor": "aarch64"},
        {"flags": "", "system": "darwin"},
    ],
    ids=["has avx2", "built on this machine", "ARM", "macOS"],
)
def test_whisper_may_run_everywhere_else(machine, other_machine):
    machine(**other_machine)

    ensure_processor_runs_whisper()


def test_the_installed_package_describes_its_wheel():
    assert "Tag:" in whisper_processor.wheel_description()

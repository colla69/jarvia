"""Checks whether the installed whisper engine can run on the processor of this machine.

The ready-made package for Linux uses AVX2 instructions. On a processor without them, the
system ends the whole process at once, and Python cannot catch that.
"""

import importlib.metadata
import platform
import sys
from pathlib import Path

from jarvia.voice.transcriber import TranscriberError

CPU_INFO_FILE = Path("/proc/cpuinfo")

# Only a package that was built for many machines has this word in its tags.
_READY_MADE_TAG = "manylinux"


def ensure_processor_runs_whisper() -> None:
    """Raise a `TranscriberError` if loading a model would end the process."""
    if sys.platform != "linux" or platform.machine() != "x86_64":
        return
    if "avx2" in CPU_INFO_FILE.read_text(encoding="utf-8").split():
        return
    if not installed_package_is_ready_made():
        return
    raise TranscriberError(
        "The processor of this machine has no AVX2, and the ready-made pywhispercpp package "
        'needs it. Run "jarvia engine build" once on this machine. '
        "Add --graphics-card to use a graphics card."
    )


def installed_package_is_ready_made() -> bool:
    """Whether the installed pywhispercpp was built for many machines, and not on this one."""
    return _READY_MADE_TAG in wheel_description()


def wheel_description() -> str:
    """The WHEEL file of the installed pywhispercpp. Raise `PackageNotFoundError` without it."""
    return importlib.metadata.distribution("pywhispercpp").read_text("WHEEL") or ""

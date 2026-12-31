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
    if _READY_MADE_TAG not in _wheel_description():
        return
    raise TranscriberError(
        "The processor of this machine has no AVX2, and the ready-made pywhispercpp package "
        "needs it. Build the package on this machine: "
        f"{sys.executable} -m pip install --force-reinstall --no-deps "
        "--no-binary pywhispercpp pywhispercpp "
        "(put GGML_VULKAN=1 before the command to use a graphics card)"
    )


def _wheel_description() -> str:
    return importlib.metadata.distribution("pywhispercpp").read_text("WHEEL") or ""

"""Loads the libraries of a speech-to-text package that `jarvia engine build` built.

Such a package keeps `libwhisper.so.1` and the `libggml*.so.0` libraries beside
`_pywhispercpp`, but its files look for them in the build folder of pip, which is gone after
the build. Once Jarvia has loaded them for everyone, the system uses them for `_pywhispercpp`.
"""

import ctypes
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path

from jarvia.voice.transcriber import TranscriberError

# Each library needs the ones before it.
ENGINE_LIBRARY_NAMES = (
    "libggml-base.so.0",
    "libggml-cpu.so.0",
    "libggml-vulkan.so.0",
    "libggml.so.0",
    "libwhisper.so.1",
)


def load_engine_libraries(folder: Path, load: Callable[[str], object]) -> list[Path]:
    """Load each engine library that `folder` holds, in order, and return the loaded paths.

    A missing library is skipped: the ready-made package has none, and a build without the
    graphics card has no `libggml-vulkan.so.0`.

    Example:
        load_engine_libraries(engine_library_folder(), load_library_for_everyone)
    """
    if not sys.platform.startswith("linux"):
        return []
    loaded_paths: list[Path] = []
    for name in ENGINE_LIBRARY_NAMES:
        path = folder / name
        if not path.is_file():
            continue
        try:
            load(str(path))
        except OSError as error:
            raise TranscriberError(
                f"The speech engine library {path} cannot be loaded: {error}"
            ) from error
        loaded_paths.append(path)
    return loaded_paths


def load_library_for_everyone(path: str) -> object:
    return ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)


def engine_library_folder() -> Path:
    return Path(sysconfig.get_paths()["platlib"])

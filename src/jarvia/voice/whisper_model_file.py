"""Fetches the file of a whisper model once and keeps it on the machine.

`pywhispercpp` can fetch a model too, but it keeps an error page or half a file as the model.
"""

import os
import shutil
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

from jarvia.voice.transcriber import TranscriberError

MODELS_ADDRESS = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main"
_SECONDS_WITHOUT_AN_ANSWER = 30
_BYTES_PER_MEGABYTE = 1_000_000


def ensure_model_file(model: str, models_folder: Path, announce: Callable[[str], None]) -> Path:
    """The path of the model file. Fetch it first if it is missing, and announce that."""
    model_file = models_folder / f"ggml-{model}.bin"
    if model_file.is_file():
        return model_file
    try:
        _create_models_folder(models_folder)
        _fetch(model, model_file, announce)
    except (OSError, HTTPException) as error:
        raise TranscriberError(f"The speech model {model} cannot be fetched: {error}") from error
    return model_file


def _create_models_folder(models_folder: Path) -> None:
    # Without `parents`: a helper folder that holds only the models would look finished.
    models_folder.mkdir(exist_ok=True)
    # The helper folder is a git repository, and a model is far too big for a commit.
    (models_folder / ".gitignore").write_text("*\n", encoding="utf-8")


def _fetch(model: str, model_file: Path, announce: Callable[[str], None]) -> None:
    # The model gets its name only when it is complete.
    temporary_file = model_file.with_name(f"{model_file.name}.{os.getpid()}.tmp")
    address = f"{MODELS_ADDRESS}/{model_file.name}"
    try:
        with urlopen(address, timeout=_SECONDS_WITHOUT_AN_ANSWER) as answer:
            size = int(answer.headers["Content-Length"])
            announce(
                f"Fetching the speech model {model}, {size / _BYTES_PER_MEGABYTE:.0f} MB, "
                f"from {MODELS_ADDRESS} into {model_file.parent}."
            )
            with temporary_file.open("wb") as opened_file:
                shutil.copyfileobj(answer, opened_file)
        fetched_size = temporary_file.stat().st_size
        if fetched_size != size:
            raise OSError(f"only {fetched_size} of {size} bytes arrived")
        temporary_file.replace(model_file)
    finally:
        temporary_file.unlink(missing_ok=True)

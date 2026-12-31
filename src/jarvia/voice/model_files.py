"""The files of the speech models, which are too large to ship with Jarvia."""

import hashlib
import http.client
import os
import tempfile
import urllib.request
from pathlib import Path

from jarvia.helper import helper_folder

MODELS_FOLDER_NAME = "models"
_LONGEST_WAIT_SECONDS = 30
_PIECE_BYTES = 1024 * 1024


class ModelFileError(Exception):
    """A model file cannot be fetched. The message names the file and the problem."""


def models_folder() -> Path:
    """The folder with the model files. It does not have to exist yet."""
    return helper_folder() / MODELS_FOLDER_NAME


def fetch_model_file(name: str, url: str, sha256: str) -> Path:
    """Return the path of the model file, and fetch the file first if it is missing.

    A file that is there is taken as it is, so a new version of a model needs a new name.

        path = fetch_model_file("voice-1.onnx", "https://example.com/voice.onnx", "9f86d0…")
    """
    path = models_folder() / name
    if path.exists():
        return path
    try:
        create_models_folder(path.parent)
        _download(path, url, sha256)
    except (OSError, http.client.HTTPException) as error:
        raise ModelFileError(f"The model file {name} cannot be fetched: {error}") from error
    return path


def create_models_folder(folder: Path) -> None:
    """Create the models folder, which git ignores. The helper folder must exist already."""
    # Without its parents: Jarvia takes a helper folder that exists for one that is set up.
    folder.mkdir(exist_ok=True)
    # The helper folder is a git repository, and the models are too large for it.
    (folder / ".gitignore").write_text("*\n", encoding="utf-8")


def _download(path: Path, url: str, sha256: str) -> None:
    handle, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.")
    try:
        digest = hashlib.sha256()
        with (
            open(handle, "wb") as temporary_file,
            urllib.request.urlopen(url, timeout=_LONGEST_WAIT_SECONDS) as download,
        ):
            while piece := download.read(_PIECE_BYTES):
                digest.update(piece)
                temporary_file.write(piece)
        if digest.hexdigest() != sha256:
            raise ModelFileError(
                f"The model file {path.name} from {url} has the wrong checksum: "
                f"{digest.hexdigest()} instead of {sha256}"
            )
        os.replace(temporary_name, path)
    except BaseException:
        # This includes Ctrl+C.
        os.unlink(temporary_name)
        raise

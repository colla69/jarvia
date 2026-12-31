"""The fetch runs for real here, from a folder on this machine instead of the web."""

import io

import pytest

from jarvia.voice import whisper_model_file
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.whisper_model_file import ensure_model_file


@pytest.fixture
def web_folder(tmp_path, monkeypatch):
    folder = tmp_path / "web"
    folder.mkdir()
    monkeypatch.setattr(whisper_model_file, "MODELS_ADDRESS", folder.as_uri())
    return folder


@pytest.fixture
def models_folder(tmp_path):
    return tmp_path / "helper" / "models"


def test_a_missing_model_is_announced_and_fetched_once(web_folder, models_folder):
    (web_folder / "ggml-small.bin").write_bytes(b"m" * 3_000_000)
    models_folder.parent.mkdir()
    lines = []

    model_file = ensure_model_file("small", models_folder, lines.append)
    again = ensure_model_file("small", models_folder, lines.append)

    assert model_file == again == models_folder / "ggml-small.bin"
    assert model_file.stat().st_size == 3_000_000
    assert lines == [
        f"Fetching the speech model small, 3 MB, from {web_folder.as_uri()} into {models_folder}."
    ]


def test_git_ignores_the_models_in_the_helper_folder(web_folder, models_folder):
    (web_folder / "ggml-small.bin").write_bytes(b"model")
    models_folder.parent.mkdir()

    ensure_model_file("small", models_folder, print)

    assert (models_folder / ".gitignore").read_text() == "*\n"


def test_a_model_that_does_not_exist_is_named(web_folder, models_folder):
    models_folder.parent.mkdir()

    with pytest.raises(TranscriberError, match="speech model huge cannot be fetched"):
        ensure_model_file("huge", models_folder, pytest.fail)


def test_a_missing_helper_folder_is_not_created(web_folder, models_folder):
    # `ensure_helper_folder` would take a folder with only the models for a finished helper.
    (web_folder / "ggml-small.bin").write_bytes(b"model")

    with pytest.raises(TranscriberError, match="cannot be fetched"):
        ensure_model_file("small", models_folder, print)

    assert not models_folder.parent.exists()


def test_a_broken_fetch_leaves_no_model_behind(web_folder, models_folder, monkeypatch):
    class CutOffAnswer(io.BytesIO):
        headers = {"Content-Length": "100"}

    monkeypatch.setattr(
        whisper_model_file, "urlopen", lambda address, timeout: CutOffAnswer(b"half")
    )
    models_folder.parent.mkdir()

    with pytest.raises(TranscriberError, match="4 of 100 bytes"):
        ensure_model_file("small", models_folder, print)

    assert [path.name for path in models_folder.iterdir()] == [".gitignore"]


def test_an_answer_without_a_size_is_refused(web_folder, models_folder, monkeypatch):
    class ChunkedAnswer(io.BytesIO):
        headers = {}

    monkeypatch.setattr(
        whisper_model_file, "urlopen", lambda address, timeout: ChunkedAnswer(b"model")
    )
    models_folder.parent.mkdir()

    with pytest.raises(TranscriberError, match="did not say how big"):
        ensure_model_file("small", models_folder, print)

    assert [path.name for path in models_folder.iterdir()] == [".gitignore"]

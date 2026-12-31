import hashlib
import io
import urllib.request

import pytest

from jarvia.voice.model_files import ModelFileError, fetch_model_file, models_folder

CONTENT = b"a made-up model"
CHECKSUM = hashlib.sha256(CONTENT).hexdigest()


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    folder = tmp_path / "helper"
    folder.mkdir()
    monkeypatch.setenv("JARVIA_HOME", str(folder))
    return folder


@pytest.fixture
def url(tmp_path):
    source = tmp_path / "source.onnx"
    source.write_bytes(CONTENT)
    return source.as_uri()


def _model_names():
    return [path.name for path in models_folder().iterdir() if path.name != ".gitignore"]


def test_fetches_a_missing_file_into_the_models_folder(helper, url):
    path = fetch_model_file("made-up.onnx", url, CHECKSUM)

    assert path == helper / "models" / "made-up.onnx"
    assert path.read_bytes() == CONTENT
    assert _model_names() == ["made-up.onnx"]


def test_does_not_fetch_a_file_that_is_there(url):
    path = fetch_model_file("made-up.onnx", url, CHECKSUM)

    assert fetch_model_file("made-up.onnx", "file:///missing", CHECKSUM) == path


def test_git_ignores_the_models(helper, url):
    fetch_model_file("made-up.onnx", url, CHECKSUM)

    assert (helper / "models" / ".gitignore").read_text() == "*\n"


def test_a_wrong_checksum_is_an_error_and_leaves_nothing(url):
    with pytest.raises(ModelFileError, match="made-up.onnx.*checksum"):
        fetch_model_file("made-up.onnx", url, "0" * 64)

    assert _model_names() == []


@pytest.mark.parametrize(
    ("interruption", "raised"),
    [(OSError("connection lost"), ModelFileError), (KeyboardInterrupt(), KeyboardInterrupt)],
)
def test_an_interrupted_write_leaves_nothing(monkeypatch, interruption, raised):
    class BrokenDownload(io.BytesIO):
        def read(self, size=-1):
            piece = super().read(4)
            if not piece:
                raise interruption
            return piece

    monkeypatch.setattr(urllib.request, "urlopen", lambda *_, **__: BrokenDownload(CONTENT))

    with pytest.raises(raised):
        fetch_model_file("made-up.onnx", "https://example.com/made-up.onnx", CHECKSUM)

    assert _model_names() == []


def test_an_address_without_a_file_is_an_error(tmp_path):
    with pytest.raises(ModelFileError, match="made-up.onnx"):
        fetch_model_file("made-up.onnx", (tmp_path / "missing").as_uri(), CHECKSUM)


def test_never_creates_the_helper_folder(helper, url):
    # Jarvia takes a helper folder that exists for a finished one and would not set it up.
    helper.rmdir()

    with pytest.raises(ModelFileError):
        fetch_model_file("made-up.onnx", url, CHECKSUM)

    assert not helper.exists()

import hashlib
import shlex
import sys

import pytest

from jarvia.voice import piper_engine
from jarvia.voice.model_files import ModelFileError
from jarvia.voice.piper_engine import (
    DEFAULT_VOICE,
    PiperEngine,
    VoiceMissing,
    ensure_voice,
    voice_model_path,
)

MADE_UP_FILES = {
    "en_GB-alan-medium.onnx": b"a made-up voice",
    "en_GB-alan-medium.onnx.json": b'{"audio": {"sample_rate": 22050}}',
}


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    folder = tmp_path / "my helper"
    folder.mkdir()
    monkeypatch.setenv("JARVIA_HOME", str(folder))
    return folder


@pytest.fixture
def web_folder(tmp_path, monkeypatch):
    """The voice files on this machine instead of Hugging Face, with their real checksums."""
    folder = tmp_path / "web"
    folder.mkdir()
    for name, content in MADE_UP_FILES.items():
        (folder / name).write_bytes(content)
    checksums = {
        name: hashlib.sha256(content).hexdigest() for name, content in MADE_UP_FILES.items()
    }
    monkeypatch.setattr(piper_engine, "DEFAULT_VOICE_ADDRESS", folder.as_uri())
    monkeypatch.setattr(piper_engine, "DEFAULT_VOICE_CHECKSUMS", checksums)
    return folder


def test_the_default_voice_is_announced_and_fetched_once(helper, web_folder):
    lines = []

    path = ensure_voice(DEFAULT_VOICE, lines.append)
    again = ensure_voice(DEFAULT_VOICE, lines.append)

    models = helper / "models"
    assert path == again == models / "en_GB-alan-medium.onnx"
    for name, content in MADE_UP_FILES.items():
        assert (models / name).read_bytes() == content
    assert lines == [
        f"Fetching the voice en_GB-alan-medium, about 63 MB, from Hugging Face into {models}."
    ]


def test_the_fetched_voice_stays_out_of_git(helper, web_folder):
    ensure_voice(DEFAULT_VOICE, print)

    assert (helper / "models" / ".gitignore").read_text(encoding="utf-8") == "*\n"


def test_a_missing_settings_file_of_the_default_voice_is_fetched_alone(helper, web_folder):
    models = helper / "models"
    models.mkdir()
    (models / "en_GB-alan-medium.onnx").write_bytes(b"the voice that is there")

    ensure_voice(DEFAULT_VOICE, print)

    assert (models / "en_GB-alan-medium.onnx").read_bytes() == b"the voice that is there"
    assert (models / "en_GB-alan-medium.onnx.json").exists()


def test_a_default_voice_with_the_wrong_checksum_is_refused(helper, web_folder):
    (web_folder / "en_GB-alan-medium.onnx").write_bytes(b"an error page")

    with pytest.raises(ModelFileError, match="wrong checksum"):
        ensure_voice(DEFAULT_VOICE, print)

    assert not (helper / "models" / "en_GB-alan-medium.onnx").exists()


def test_another_voice_is_not_fetched(helper, web_folder):
    lines = []

    path = ensure_voice("de_DE-thorsten-medium", lines.append)

    assert path == helper / "models" / "de_DE-thorsten-medium.onnx"
    assert lines == []
    assert not path.exists()


def test_the_voice_lies_in_the_models_folder_of_the_helper_folder(helper):
    path = voice_model_path("en_GB-alan-medium")

    assert path == helper / "models" / "en_GB-alan-medium.onnx"


def test_a_missing_voice_names_a_command_for_the_python_of_jarvia(helper):
    path = voice_model_path("en_GB-alan-medium")

    with pytest.raises(VoiceMissing) as error_info:
        PiperEngine(path)

    command = str(error_info.value).split("Fetch it with: ", 1)[1]
    assert shlex.split(command) == [
        sys.executable,
        "-m",
        "piper_tts.download_voices",
        "en_GB-alan-medium",
        "--download-dir",
        str(helper / "models"),
    ]


def test_a_missing_voice_keeps_the_models_folder_out_of_git(helper):
    with pytest.raises(VoiceMissing):
        PiperEngine(voice_model_path("en_GB-alan-medium"))

    assert (helper / "models" / ".gitignore").read_text(encoding="utf-8") == "*\n"


def test_a_missing_voice_in_another_folder_leaves_its_gitignore_alone(tmp_path):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("build/\n", encoding="utf-8")

    with pytest.raises(VoiceMissing):
        PiperEngine(tmp_path / "my-voice.onnx")

    assert gitignore.read_text(encoding="utf-8") == "build/\n"


def test_a_voice_without_its_settings_file_is_missing(helper):
    path = voice_model_path("en_GB-alan-medium")
    path.parent.mkdir()
    path.write_bytes(b"a made-up voice")

    with pytest.raises(VoiceMissing, match="en_GB-alan-medium"):
        PiperEngine(path)

import shlex
import sys

import pytest

from jarvia.voice.piper_engine import PiperEngine, VoiceMissing, voice_model_path


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    folder = tmp_path / "my helper"
    folder.mkdir()
    monkeypatch.setenv("JARVIA_HOME", str(folder))
    return folder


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

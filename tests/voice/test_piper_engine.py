from pathlib import Path

import pytest

from jarvia.voice.piper_engine import PiperEngine, VoiceMissing, voice_model_path


def test_the_voice_lies_in_the_models_folder_of_the_helper_folder():
    path = voice_model_path(Path("/made/up/helper"), "en_GB-alan-medium")

    assert path == Path("/made/up/helper/models/en_GB-alan-medium.onnx")


def test_a_missing_voice_says_how_to_fetch_it(tmp_path):
    path = voice_model_path(tmp_path, "en_GB-alan-medium")

    with pytest.raises(VoiceMissing) as error_info:
        PiperEngine(path)

    message = str(error_info.value)
    assert "en_GB-alan-medium" in message
    assert f"piper_tts.download_voices en_GB-alan-medium --download-dir {path.parent}" in message

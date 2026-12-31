"""The speech engine on Piper, which runs on this machine."""

import contextlib
import shlex
import sys
from collections.abc import Iterator
from pathlib import Path

from jarvia.voice.model_files import create_models_folder, models_folder
from jarvia.voice.speech_engine import SpokenSound

DEFAULT_VOICE = "en_GB-alan-medium"
DEFAULT_SPEED = 1.15


class VoiceMissing(Exception):
    """The files of the voice are not in the models folder. The message says how to get them."""


def voice_model_path(voice: str) -> Path:
    """Where the voice file lies: `models/<voice>.onnx` in the helper folder."""
    return models_folder() / f"{voice}.onnx"


class PiperEngine:
    """Speaks with one Piper voice, which it loads once and keeps.

    `speed` 1.0 is the voice's own speed; 1.15 speaks a little faster.
    """

    def __init__(self, model_path: Path, speed: float = DEFAULT_SPEED) -> None:
        # Piper needs the voice and its settings, which lie beside it as `<voice>.onnx.json`.
        settings_path = model_path.with_name(f"{model_path.name}.json")
        if not model_path.is_file() or not settings_path.is_file():
            raise VoiceMissing(_how_to_fetch(model_path))
        # The import waits until here, so that the rest of Jarvia starts without Piper.
        from piper_tts import PiperVoice, SynthesisConfig

        self._voice = PiperVoice.load(model_path)
        # Piper counts the length of each sound, so a faster speed is a shorter length.
        self._synthesis_config = SynthesisConfig(length_scale=1.0 / speed)

    def synthesize(self, text: str) -> Iterator[SpokenSound]:
        for chunk in self._voice.synthesize(text, syn_config=self._synthesis_config):
            yield SpokenSound(samples=chunk.audio_float_array, sample_rate=chunk.sample_rate)


def _how_to_fetch(model_path: Path) -> str:
    # The folder gets its `.gitignore` now, because the command below does not write one, and
    # the helper folder is a git repository. A helper folder that is not set up yet stays as it
    # is: the message still names the command. Any other folder may have its own `.gitignore`.
    if model_path.parent == models_folder():
        with contextlib.suppress(OSError):
            create_models_folder(models_folder())
    voice = model_path.stem
    # The Python of Jarvia's own venv, which has `piper_tts`. The quotes keep a space in a path.
    command = shlex.join(
        [
            sys.executable,
            "-m",
            "piper_tts.download_voices",
            voice,
            "--download-dir",
            str(model_path.parent),
        ]
    )
    return f"The voice {voice} is not in {model_path.parent}. Fetch it with: {command}"

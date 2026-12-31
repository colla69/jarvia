"""The speech engine on Piper, which runs on this machine."""

from collections.abc import Iterator
from pathlib import Path

from jarvia.voice.speech_engine import Sound

DEFAULT_VOICE = "en_GB-alan-medium"
DEFAULT_SPEED = 1.15
MODELS_FOLDER_NAME = "models"


class VoiceMissing(Exception):
    """The files of the voice are not in the models folder. The message says how to get them."""


def voice_model_path(helper_folder: Path, voice: str) -> Path:
    """Where the voice file lies: `models/<voice>.onnx` in the helper folder."""
    return helper_folder / MODELS_FOLDER_NAME / f"{voice}.onnx"


class PiperEngine:
    """Speaks with one Piper voice, which it loads once and keeps.

    `speed` 1.0 is the voice's own speed; 1.15 speaks a little faster.
    """

    def __init__(self, model_path: Path, speed: float = DEFAULT_SPEED) -> None:
        if not model_path.is_file():
            raise VoiceMissing(_how_to_fetch(model_path))
        # The import waits until here, so that the rest of Jarvia starts without Piper.
        from piper_tts import PiperVoice, SynthesisConfig

        self._voice = PiperVoice.load(model_path)
        # Piper counts the length of each sound, so a faster speed is a shorter length.
        self._synthesis_config = SynthesisConfig(length_scale=1.0 / speed)

    def synthesize(self, text: str) -> Iterator[Sound]:
        for chunk in self._voice.synthesize(text, syn_config=self._synthesis_config):
            yield Sound(samples=chunk.audio_float_array, sample_rate=chunk.sample_rate)


def _how_to_fetch(model_path: Path) -> str:
    voice = model_path.stem
    return (
        f"The voice {voice} is not in {model_path.parent}. Fetch it with: "
        f"python -m piper_tts.download_voices {voice} --download-dir {model_path.parent}"
    )

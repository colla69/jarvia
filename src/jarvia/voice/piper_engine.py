"""The speech engine on Piper, which runs on this machine."""

import contextlib
import shlex
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

from jarvia.voice.model_files import create_models_folder, fetch_model_file, models_folder
from jarvia.voice.speech_engine import SpokenSound

DEFAULT_VOICE = "en_GB-alan-medium"
DEFAULT_SPEED = 1.15
# The place that `piper_tts.download_voices` fetches from, pinned to the commit whose files
# have the checksums below. The owner checked them against a download that speaks correctly.
DEFAULT_VOICE_ADDRESS = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/"
    "8d2c956a41f53fda9e69322732b123196795ab29/en/en_GB/alan/medium"
)
DEFAULT_VOICE_CHECKSUMS = {
    "en_GB-alan-medium.onnx": "149984ff0aedb53d9d5a0051f5ce5d0532bca5237d7a8f16ec624d4d98904dd1",
    "en_GB-alan-medium.onnx.json": (
        "7031e69a78c5341023de991664157704abc5c2e1e8068cdf0e91c7338fcfe685"
    ),
}
_DEFAULT_VOICE_MEGABYTES = 63


class VoiceMissing(Exception):
    """The files of the voice are not in the models folder. The message says how to get them."""


def voice_model_path(voice: str) -> Path:
    """Where the voice file lies: `models/<voice>.onnx` in the helper folder."""
    return models_folder() / f"{voice}.onnx"


def ensure_voice(voice: str, announce: Callable[[str], None]) -> Path:
    """The path of the voice file. Fetch the default voice first if it is missing, and announce it.

    Another voice has no pinned checksum, so it is not fetched; `PiperEngine` then names the
    command that fetches it. A broken fetch raises `ModelFileError`.

        engine = PiperEngine(ensure_voice(DEFAULT_VOICE, print))
    """
    model_path = voice_model_path(voice)
    if voice != DEFAULT_VOICE:
        return model_path
    folder = models_folder()
    missing_files = [name for name in DEFAULT_VOICE_CHECKSUMS if not (folder / name).exists()]
    if missing_files:
        announce(
            f"Fetching the voice {voice}, about {_DEFAULT_VOICE_MEGABYTES} MB, "
            f"from Hugging Face into {folder}."
        )
    for name in missing_files:
        fetch_model_file(name, f"{DEFAULT_VOICE_ADDRESS}/{name}", DEFAULT_VOICE_CHECKSUMS[name])
    return model_path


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

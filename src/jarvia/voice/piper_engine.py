"""The speech engine on Piper, which runs on this machine."""

import contextlib
import os
import shlex
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from jarvia.mood import Mood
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


@dataclass(frozen=True)
class MoodVoice:
    """How one mood changes the voice. Each factor multiplies the value of a plain sentence."""

    speed: float
    # How lively the sound of each part of a word is.
    noise_scale: float
    # How much the length of each part of a word varies.
    noise_w_scale: float
    volume: float
    silence_after_seconds: float


_PLAIN_VOICE = MoodVoice(
    speed=1.0, noise_scale=1.0, noise_w_scale=1.0, volume=1.0, silence_after_seconds=0.0
)
# Nobody has listened to these values yet. `jarvia voice moods` speaks each row.
MOOD_VOICES = {
    Mood.PLAIN: _PLAIN_VOICE,
    Mood.LIGHT: MoodVoice(
        speed=1.08, noise_scale=1.4, noise_w_scale=1.8, volume=1.0, silence_after_seconds=0.1
    ),
    Mood.GRAVE: MoodVoice(
        speed=0.82, noise_scale=0.8, noise_w_scale=0.8, volume=0.85, silence_after_seconds=0.4
    ),
    Mood.URGENT: MoodVoice(
        speed=1.15, noise_scale=1.0, noise_w_scale=0.7, volume=1.0, silence_after_seconds=0.0
    ),
}
# With `mouth.moods = false`, every mood sounds plain.
PLAIN_VOICE_FOR_EVERY_MOOD = {mood: _PLAIN_VOICE for mood in Mood}


def threads_for_each_chunk(parallel_chunks: int, cores: int | None = None) -> int | None:
    """How many processor threads one chunk gets when `parallel_chunks` are made at once.

    `None` for 1 chunk at a time: Piper then keeps its own choice, as before.

        PiperEngine(model_path, threads=threads_for_each_chunk(2))
    """
    if parallel_chunks <= 1:
        return None
    available_cores = cores if cores is not None else (os.cpu_count() or 1)
    return max(1, available_cores // parallel_chunks)


class PiperEngine:
    """Speaks with one Piper voice, which it loads once and keeps.

    `speed` 1.0 is the voice's own speed; 1.15 speaks a little faster. `mood_voices` changes
    the voice for each mood. With `threads`, the voice uses that many processor threads for
    one text, and several threads may call `synthesize` at the same time. Without it, the
    voice keeps Piper's own settings, and only one thread may call `synthesize` at a time.
    """

    def __init__(
        self,
        model_path: Path,
        speed: float = DEFAULT_SPEED,
        mood_voices: Mapping[Mood, MoodVoice] = MOOD_VOICES,
        threads: int | None = None,
    ) -> None:
        # Piper needs the voice and its settings, which lie beside it as `<voice>.onnx.json`.
        settings_path = model_path.with_name(f"{model_path.name}.json")
        if not model_path.is_file() or not settings_path.is_file():
            raise VoiceMissing(_how_to_fetch(model_path))
        # The import waits until here, so that the rest of Jarvia starts without Piper.
        from piper_tts import PiperVoice, SynthesisConfig

        self._voice = PiperVoice.load(model_path)
        if threads is not None:
            _use_threads(self._voice, model_path, threads)
            _one_phonemize_at_a_time(self._voice)
        self._mood_voices = mood_voices
        voice_settings = self._voice.config
        self._synthesis_configs = {
            mood: SynthesisConfig(
                # Piper counts the length of each sound, so a faster speed is a shorter length.
                length_scale=1.0 / (speed * mood_voice.speed),
                noise_scale=voice_settings.noise_scale * mood_voice.noise_scale,
                noise_w_scale=voice_settings.noise_w_scale * mood_voice.noise_w_scale,
                volume=mood_voice.volume,
            )
            for mood, mood_voice in mood_voices.items()
        }

    def synthesize(self, text: str, mood: Mood = Mood.PLAIN) -> Iterator[SpokenSound]:
        config = self._synthesis_configs[mood]
        for chunk in self._voice.synthesize(text, syn_config=config):
            yield SpokenSound(samples=chunk.audio_float_array, sample_rate=chunk.sample_rate)

    def silence_after(self, mood: Mood) -> float:
        return self._mood_voices[mood].silence_after_seconds


def _use_threads(voice, model_path: Path, threads: int) -> None:
    """Load the model once more into the voice, with `threads` processor threads for one run.

    `PiperVoice.load` takes no session options, so the session it made is replaced. An
    `onnxruntime` session allows runs from several threads at the same time.
    """
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = threads
    voice.session = onnxruntime.InferenceSession(
        str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
    )


def _one_phonemize_at_a_time(voice) -> None:
    """Let only one thread at a time turn text into sounds of speech.

    Piper does that with espeak-ng, which keeps its state for the whole program. Only the
    model runs of several texts overlap.
    """
    phonemize_alone = voice.phonemize
    lock = threading.Lock()

    def phonemize_with_the_lock(*arguments, **keyword_arguments):
        with lock:
            return phonemize_alone(*arguments, **keyword_arguments)

    voice.phonemize = phonemize_with_the_lock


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

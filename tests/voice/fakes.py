"""Stand-ins for the microphone and the speech model, and the sound files that tests hear."""

import wave
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from jarvia.voice.audio_source import FRAME_SAMPLES, SAMPLE_RATE, Sound


class WavFileSource:
    """Plays a WAV file of 16 kHz mono 16-bit sound. Silence fills up the last frame."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def frames(self) -> Iterator[Sound]:
        with wave.open(str(self._path), "rb") as wav_file:
            sound_format = (
                wav_file.getframerate(),
                wav_file.getnchannels(),
                wav_file.getsampwidth(),
            )
            assert sound_format == (SAMPLE_RATE, 1, 2)
            while content := wav_file.readframes(FRAME_SAMPLES):
                samples = np.frombuffer(content, dtype="<i2").astype(np.int16)
                yield np.pad(samples, (0, FRAME_SAMPLES - len(samples)))


class FakeDetector:
    """Gives the listed numbers one by one, one for each frame."""

    def __init__(self, probabilities: list[float]) -> None:
        self._remaining_probabilities = iter(probabilities)

    def speech_probability(self, frame: Sound) -> float:
        return next(self._remaining_probabilities)


def numbered_sound(frame_count: int) -> Sound:
    """Sound in which each sample is the number of its frame, so a test can tell frames apart."""
    return np.repeat(np.arange(frame_count, dtype=np.int16), FRAME_SAMPLES)


def write_wav(path: Path, sound: Sound) -> None:
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(sound.astype("<i2").tobytes())

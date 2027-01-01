import numpy as np

from jarvia.voice.audio_source import FRAME_SAMPLES
from jarvia.voice.sound_level import LevelReportingSource, level_of


def frame_of_amplitude(amplitude):
    samples = np.arange(FRAME_SAMPLES)
    wave = amplitude * np.sin(2 * np.pi * 440 * samples / 16_000)
    return wave.astype(np.int16)


def test_silence_gives_nothing():
    assert level_of(np.zeros(FRAME_SAMPLES, dtype=np.int16)) == 0.0


def test_a_loud_frame_gives_the_full_level():
    assert level_of(frame_of_amplitude(30_000)) == 1.0


def test_a_middle_frame_lies_between():
    assert 0.2 < level_of(frame_of_amplitude(2_800)) < 0.8


class FakeSource:
    def __init__(self, frames):
        self._frames = frames

    def frames(self):
        yield from self._frames


def test_the_levels_come_at_most_fifteen_times_a_second_and_every_frame_passes():
    frames = [frame_of_amplitude(2_800) for _ in range(10)]
    # One frame each 0.032 seconds, as from the microphone.
    times = iter(step * 0.032 for step in range(10))
    levels = []
    source = LevelReportingSource(FakeSource(frames), levels.append, clock=lambda: next(times))

    passed = list(source.frames())

    assert len(passed) == 10
    # At 0.0, 0.096, 0.192 and 0.288 seconds: each at least a fifteenth of a second apart.
    assert len(levels) == 4

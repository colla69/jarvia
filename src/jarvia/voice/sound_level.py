"""How loud the microphone is, for the orb of the window."""

import time
from collections.abc import Callable, Iterator

import numpy as np

from jarvia.voice.audio_source import AudioSource, Sound

# The root mean square of normal speech into a headset lies near 2000, so that gives 0.5.
ROOT_MEAN_SQUARE_OF_FULL_LEVEL = 4000.0
MOST_LEVELS_PER_SECOND = 15


def level_of(frame: Sound) -> float:
    """The loudness of one frame, from 0.0 for silence to 1.0 for loud speech or more."""
    if len(frame) == 0:
        return 0.0
    samples = frame.astype(np.float64)
    root_mean_square = float(np.sqrt(np.mean(samples * samples)))
    return min(root_mean_square / ROOT_MEAN_SQUARE_OF_FULL_LEVEL, 1.0)


class LevelReportingSource:
    """Passes the frames of a source on, and reports their loudness on the way.

    `on_sound_level` gets `level_of(frame)` at most `MOST_LEVELS_PER_SECOND` times a second,
    in the thread that reads the frames.

    Example:
        source = LevelReportingSource(Microphone(), print)
        for frame in source.frames():
            ...
    """

    def __init__(
        self,
        source: AudioSource,
        on_sound_level: Callable[[float], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._source = source
        self._on_sound_level = on_sound_level
        self._clock = clock

    def frames(self) -> Iterator[Sound]:
        seconds_between_levels = 1 / MOST_LEVELS_PER_SECOND
        last_level_at = -float("inf")
        for frame in self._source.frames():
            now = self._clock()
            if now - last_level_at >= seconds_between_levels:
                last_level_at = now
                self._on_sound_level(level_of(frame))
            yield frame

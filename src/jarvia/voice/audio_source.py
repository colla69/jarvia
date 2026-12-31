"""Where sound comes from, and the one format that all parts of the ears use."""

from collections.abc import Iterator
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

# One number of 16 bits per sample, one channel.
type Sound = NDArray[np.int16]

SAMPLE_RATE = 16_000
# The Silero model takes exactly this many samples at a time: 0.032 seconds.
FRAME_SAMPLES = 512


class AudioSourceError(Exception):
    """No more sound comes from the source. The message names the source and the problem."""


class AudioSource(Protocol):
    def frames(self) -> Iterator[Sound]:
        """Yield the sound as it comes, in frames of `FRAME_SAMPLES` samples.

        Raise `AudioSourceError` once if the source cannot give sound or stops giving it.
        """
        ...

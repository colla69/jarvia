"""The interface of every engine that turns speech into text."""

from typing import Protocol

import numpy

SAMPLES_PER_SECOND = 16_000


class TranscriberError(Exception):
    """Speech cannot be turned into text. The message names the problem."""


class Transcriber(Protocol):
    def transcribe(self, sound: numpy.ndarray) -> str:
        """Return the text of one utterance, or "" if nobody said anything.

        `sound` has one dimension: 16 kHz mono, as decimal numbers from -1 to 1.
        """
        ...

"""The interface of an engine that turns text into sound."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import numpy
from numpy.typing import NDArray


@dataclass(frozen=True)
class SpokenSound:
    """A piece of mono sound: samples between -1 and 1, and how many of them make one second."""

    samples: NDArray[numpy.float32]
    sample_rate: int


class SpeechEngine(Protocol):
    def synthesize(self, text: str) -> Iterator[SpokenSound]:
        """Yield the spoken text as pieces of sound, in order, as each piece is ready."""
        ...

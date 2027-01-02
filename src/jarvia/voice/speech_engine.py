"""The interface of an engine that turns text into sound."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import numpy
from numpy.typing import NDArray

from jarvia.mood import Mood


@dataclass(frozen=True)
class SpokenSound:
    """A piece of mono sound: samples between -1 and 1, and how many of them make one second."""

    samples: NDArray[numpy.float32]
    sample_rate: int

    def at_rate(self, sample_rate: int) -> "SpokenSound":
        """The same sound with another number of samples in each second."""
        sample_count = round(len(self.samples) * sample_rate / self.sample_rate)
        old_positions = numpy.arange(len(self.samples))
        new_positions = numpy.arange(sample_count) * self.sample_rate / sample_rate
        # Straight lines between the samples are good enough for speech.
        samples = numpy.interp(new_positions, old_positions, self.samples)
        return SpokenSound(samples=samples.astype(numpy.float32), sample_rate=sample_rate)


class SpeechEngine(Protocol):
    def synthesize(self, text: str, mood: Mood = Mood.PLAIN) -> Iterator[SpokenSound]:
        """Yield the text spoken in the mood as pieces of sound, in order, as each is ready."""
        ...

    def silence_after(self, mood: Mood) -> float:
        """How many seconds of silence follow a sentence in this mood."""
        ...

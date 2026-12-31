"""Tells speech from other sound. Each real engine sits behind this interface."""

from typing import Protocol

from jarvia.voice.audio_source import Sound


class SpeechDetector(Protocol):
    def speech_probability(self, frame: Sound) -> float:
        """Say how likely the frame holds speech, from 0 to 1.

        The frames must come in order, because a detector may remember the ones before.
        """
        ...

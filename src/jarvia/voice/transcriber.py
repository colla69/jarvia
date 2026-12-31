"""The interface of every engine that turns speech into text."""

from typing import Protocol

from jarvia.voice.audio_source import Sound


class TranscriberError(Exception):
    """Speech cannot be turned into text. The message names the problem."""


class Transcriber(Protocol):
    def transcribe(self, sound: Sound) -> str:
        """Return the text of one utterance, or "" if nobody said anything.

        `sound` has one dimension, with `SAMPLE_RATE` samples per second.
        """
        ...

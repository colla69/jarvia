"""Ears and a mouth made of text, for a conversation without audio."""

from typing import TextIO

from jarvia.mood import Mood

PROMPT = "> "


class LineListener:
    """Takes each line of a text stream as one utterance."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream

    def next_utterance(self) -> str | None:
        if self._stream.isatty():
            print(PROMPT, end="", flush=True)
        line = self._stream.readline()
        if not line:
            return None
        return line.rstrip("\r\n")


class PrintSpeaker:
    """Prints each text on a line of its own. The mood does not show."""

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        print(text, flush=True)

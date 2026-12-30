"""Ears and a mouth made of text, for a conversation without audio."""

from typing import TextIO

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
    """Prints each text on a line of its own."""

    def say(self, text: str) -> None:
        print(text, flush=True)

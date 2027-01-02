"""The parts a conversation connects. Each real engine sits behind one of these."""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from jarvia.mood import Mood


class Listener(Protocol):
    def next_utterance(self) -> str | None:
        """Return the next thing the owner said, or None when there is no more input."""
        ...


class Brain(Protocol):
    def ask(self, text: str) -> Iterator[str]:
        """Yield the answer as pieces of text, in order, as they arrive."""
        ...


@runtime_checkable
class NoticeSource(Protocol):
    def next_notice(self, timeout: float) -> str | None:
        """Return the next thing to say unasked, or None if none came within `timeout` seconds."""
        ...


class Speaker(Protocol):
    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """Speak one piece of text in the mood and return when it is done.

        The text holds no mark of a mood. A speaker that only shows text ignores the mood.
        """
        ...


@runtime_checkable
class PreparingSpeaker(Protocol):
    """A speaker that can start on a text before it is said, such as the voice."""

    def prepare(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """Start to make the sound of a text that `say` gets later, and return at once.

        Nothing is heard or shown until `say`.
        """
        ...

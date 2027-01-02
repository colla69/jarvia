"""A fake speech engine and a fake audio sink, so tests load no voice and open no device."""

import threading
from collections.abc import Callable, Iterator

import numpy

from jarvia.mood import Mood
from jarvia.voice.speech_engine import SpokenSound

FAKE_SAMPLE_RATE = 16000


def sound_of(text: str) -> SpokenSound:
    """A made-up sound that remembers its text in its length, so a test can tell sounds apart."""
    return SpokenSound(
        samples=numpy.zeros(len(text), dtype=numpy.float32), sample_rate=FAKE_SAMPLE_RATE
    )


class FakeEngine:
    """Turns each text into one sound and notes what it synthesized.

    A test that sets `hold_back` makes the engine wait before the text that `hold_back` names,
    until the test calls `release`. `silences` gives the seconds of silence after each mood.
    """

    def __init__(
        self, hold_back: str | None = None, silences: dict[Mood, float] | None = None
    ) -> None:
        self.synthesized_texts: list[str] = []
        self.synthesized_moods: list[Mood] = []
        self.hold_back = hold_back
        self.held_back = threading.Event()
        self._released = threading.Event()
        self._silences = silences or {}

    def synthesize(self, text: str, mood: Mood = Mood.PLAIN) -> Iterator[SpokenSound]:
        if text == self.hold_back:
            self.held_back.set()
            self._released.wait(timeout=5)
        self.synthesized_texts.append(text)
        self.synthesized_moods.append(mood)
        yield sound_of(text)

    def silence_after(self, mood: Mood) -> float:
        return self._silences.get(mood, 0.0)

    def release(self) -> None:
        self._released.set()


class FakeSink:
    """Notes each sound it plays, with what the engine had synthesized by then.

    With `play_until_stopped`, each `play` lasts until `stop` is called, like a long sentence.
    A test can also call `end_the_sound` to end only the sound that plays now.
    """

    def __init__(self, engine: FakeEngine, play_until_stopped: bool = False) -> None:
        self.played_sounds: list[SpokenSound] = []
        # A test can set this to act in the instant before the sound starts.
        self.just_before_playing: Callable[[], None] = lambda: None
        self.synthesized_when_played: list[list[str]] = []
        self.playing = threading.Event()
        self.stop_calls = 0
        # A test sets this for a headset that is switched off.
        self.output_is_missing = False
        self._engine = engine
        self._play_until_stopped = play_until_stopped
        self._stopped = threading.Event()

    def play(self, sound: SpokenSound, on_started: Callable[[], None] = lambda: None) -> None:
        self.just_before_playing()
        on_started()
        self.played_sounds.append(sound)
        self.synthesized_when_played.append(list(self._engine.synthesized_texts))
        self._stopped.clear()
        self.playing.set()
        if self._play_until_stopped:
            self._stopped.wait(timeout=5)

    def check_output(self) -> None:
        if self.output_is_missing:
            raise ValueError("no sound output has a name like 'Example Buds'")

    def stop(self) -> None:
        self.stop_calls += 1
        self._stopped.set()

    def end_the_sound(self) -> None:
        self.playing.clear()
        self._stopped.set()

    def played_lengths(self) -> list[int]:
        return [len(sound.samples) for sound in self.played_sounds]

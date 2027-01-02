"""Reads a book aloud, one sentence at a time, in a thread of its own."""

import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from enum import Enum
from pathlib import Path

from jarvia.books.book import Book
from jarvia.books.bookmarks import Bookmarks, NamedMark, Place
from jarvia.books.open_book import OpenBook, minutes_to_read
from jarvia.mood import Mood
from jarvia.ports import Brain, PreparingSpeaker, Speaker

SECONDS_BEFORE_GOING_ON = 3.0
LONG_BREAK_SECONDS = 60 * 60
SENTENCES_BACK_AFTER_LONG_BREAK = 2
SENTENCES_BETWEEN_SAVES = 10
LAST_WORDS = "The end."

SLOWEST_PERCENT = 50
FASTEST_PERCENT = 200

STOP_TIMEOUT_SECONDS = 2
# A lock is not fair. Without this gap, a notice that waits for it could wait for a whole chapter.
_GAP_FOR_OTHER_SPEAKERS_SECONDS = 0.05

Clock = Callable[[], float]

logger = logging.getLogger(__name__)


class _State(Enum):
    READING = "reading"
    PAUSED = "paused"
    STOPPED = "stopped"


class Reader:
    """Reads the open book while nobody else speaks, and remembers the place.

    A text on a screen takes no time to "speak", so the reader waits after each sentence for as
    long as a voice would need for it. Otherwise a whole book would appear at once.

    `speaking` is held for each single sentence, so an answer or a notice fits between two.

    Example:
        reader = Reader(speaker, speaking, Bookmarks(helper_folder / "bookmarks.json"))
        reader.start()
        reader.open(book)
        reader.go_on_from_title()
        reader.pause()
    """

    def __init__(
        self,
        speaker: Speaker,
        speaking: threading.Lock,
        bookmarks: Bookmarks,
        *,
        clock: Clock = time.monotonic,
        wall_clock: Clock = time.time,
    ) -> None:
        self._speaker = speaker
        self._speaking = speaking
        self._bookmarks = bookmarks
        self._clock = clock
        self._wall_clock = wall_clock

        # Guards everything below. It is never held while something is spoken or while waiting
        # for `speaking`, so a command never waits for the end of a sentence.
        self._lock = threading.RLock()
        self._state = _State.STOPPED
        self._text: OpenBook | None = None
        # The next sentence to say.
        self._position = 0
        # The sentence that was said last, or None after a heading or a move.
        self._said_position: int | None = None
        self._texts_before_sentence: list[str] = []
        self._holds = 0
        self._not_before = 0.0
        self._left_at = 0.0
        self._has_unsaved_place = False
        self._sentences_since_save = 0

        self._changed = threading.Event()
        self._must_end = False
        self._thread = threading.Thread(target=self._read_until_closed, name="reader", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        """Store the place and end the thread."""
        self._must_end = True
        self.stop()
        self._thread.join(STOP_TIMEOUT_SECONDS)

    # What the reader is doing

    @property
    def is_active(self) -> bool:
        """Whether a book is being read or paused."""
        return self._state != _State.STOPPED

    @property
    def book(self) -> Book:
        return self._open_text().book

    @property
    def last_book_path(self) -> Path | None:
        return self._bookmarks.last_book

    @property
    def newest_mark(self) -> NamedMark | None:
        return self._bookmarks.newest_mark

    @property
    def is_at_the_end(self) -> bool:
        with self._lock:
            return self._position == self._open_text().end

    @property
    def heading(self) -> str:
        with self._lock:
            return self._open_text().heading_of(self.chapter)

    @property
    def percent_of_chapter(self) -> int:
        with self._lock:
            return self._open_text().percent_before(self._position, self.chapter)

    @property
    def minutes_left_in_chapter(self) -> float:
        with self._lock:
            return self._open_text().minutes_after(self._position, self.chapter)

    @property
    def chapter(self) -> int:
        """The chapter that the owner hears. The next one begins with its heading."""
        with self._lock:
            has_just_said_sentence = self._said_position is not None
            position = self._said_position if has_just_said_sentence else self._position
            return self._open_text().chapter_at(position)

    @property
    def chapter_count(self) -> int:
        return self._open_text().chapter_count

    def chapter_called(self, number: int) -> int | None:
        return self._open_text().chapter_called(number)

    # What the owner can ask for

    def open(self, book: Book) -> None:
        """Open the book at its bookmark, paused. Raise `UnreadableBook`."""
        is_open = self._text is not None and self._text.book.path == book.path
        text = self._text if is_open else OpenBook(book)
        with self._lock:
            self._save()
            bookmark = self._bookmarks.of(book.path)
            self._text = text
            self._left_at = self._wall_clock() if bookmark is None else bookmark.left_at
            self._move_to(0 if bookmark is None else text.position_of(bookmark.place))
            # The place is the stored one until the owner goes on or moves.
            self._has_unsaved_place = False
            self._state = _State.PAUSED

    def go_on(self) -> None:
        with self._lock:
            if self._state == _State.PAUSED:
                self._go_back_after_a_long_break()
            # From now on this is the last book, also when the owner stops before a sentence.
            self._has_unsaved_place = True
            self._read_now()

    def go_on_from_title(self) -> None:
        """Go on, and say the title and the chapter first."""
        with self._lock:
            self.go_on()
            text = self._open_text()
            is_inside_chapter = not text.starts_chapter(self._position)
            headings = [as_sentence(self.heading)] if is_inside_chapter else self._heading_to_say()
            self._texts_before_sentence = [as_sentence(text.book.title), *headings]

    def pause(self) -> None:
        with self._lock:
            if self._state == _State.READING:
                self._state = _State.PAUSED
            self._save()

    def stop(self) -> None:
        with self._lock:
            self._state = _State.STOPPED
            self._save()
        self._changed.set()

    def go_back(self, sentences: int) -> None:
        """Go back this many sentences. One repeats the sentence that was said last."""
        with self._lock:
            self._read_from(self._position - sentences)

    def skip(self, sentences: int) -> None:
        """Go this many sentences ahead of the one that was said last.

        One goes on with the next sentence at once, without the rest of the wait.
        """
        with self._lock:
            if sentences > 1:
                self._move_to(self._position + sentences - 1)
            # Otherwise the place stays. A move to it would say the heading of a chapter twice.
            self._read_now()

    def move_to_paragraph_before(self) -> None:
        with self._lock:
            self._read_from(self._open_text().start_of_paragraph_before(self._position))

    def move_to_chapter(self, chapter: int) -> None:
        with self._lock:
            self._read_from(self._open_text().start_of(chapter))

    def move_to_place(self, place: Place) -> None:
        with self._lock:
            self._read_from(self._open_text().position_of(place))

    def remember_place(self) -> None:
        """Keep a named mark at this place, beside the bookmark that moves along."""
        with self._lock:
            text = self._open_text()
            self._bookmarks.add_mark(
                NamedMark(
                    name=f"{text.book.title}, {text.heading_at(self._position)}",
                    date=datetime.fromtimestamp(self._wall_clock()).date().isoformat(),
                    book_path=text.book.path,
                    place=text.place_of(self._position),
                )
            )

    def change_speed(self, percent_points: int) -> None:
        """Keep the speed for the later voice. It has no effect on text."""
        with self._lock:
            percent = self._bookmarks.speed_in_percent + percent_points
            self._bookmarks.keep_speed(min(max(percent, SLOWEST_PERCENT), FASTEST_PERCENT))

    # Making room for others

    def hold(self) -> None:
        """Read nothing until `release`. Each `hold` needs its own `release`."""
        with self._lock:
            self._holds += 1
            self._save()

    def release(self) -> None:
        with self._lock:
            self._holds -= 1
        self._changed.set()

    @contextmanager
    def held(self) -> Iterator[None]:
        """Read nothing during the `with` block."""
        self.hold()
        try:
            yield
        finally:
            self.release()

    @contextmanager
    def interruption(self) -> Iterator[None]:
        """Read nothing during the `with` block, and go on by itself a while after it."""
        with self.held():
            try:
                yield
            finally:
                self.go_on_later()

    def go_on_later(self) -> None:
        """Leave a silence before the next sentence, if a book is being read."""
        with self._lock:
            self._not_before = self._clock() + SECONDS_BEFORE_GOING_ON

    # The thread

    def read_next(self) -> float | None:
        """Say the next text if it is time. The thread calls this again and again.

        Return the seconds until there can be something to say, or None if only a command can
        change that.
        """
        seconds = self._seconds_until_next()
        if seconds is None or seconds > 0:
            return seconds
        with self._speaking:
            # Looks again, because somebody may have spoken or paused the reading meanwhile.
            text = self._take_next_text() if self._seconds_until_next() == 0 else None
            if text is not None:
                self._speaker.say(text)
        with self._lock:
            earliest = self._clock() + _GAP_FOR_OTHER_SPEAKERS_SECONDS
            self._not_before = max(self._not_before, earliest)
        return self._seconds_until_next()

    def _read_until_closed(self) -> None:
        while not self._must_end:
            try:
                seconds = self.read_next()
            except Exception:
                logger.exception("reading_failed")
                self.pause()
                seconds = None
            self._changed.wait(seconds)
            self._changed.clear()

    def _seconds_until_next(self) -> float | None:
        with self._lock:
            if self._state != _State.READING or self._holds > 0:
                return None
            return max(self._not_before - self._clock(), 0)

    def _take_next_text(self) -> str | None:
        with self._lock:
            if self._state != _State.READING or self._holds > 0:
                return None
            text = self._next_text()
            self._not_before = self._clock() + 60 * minutes_to_read(text)
            return text

    def _next_text(self) -> str:
        if self._texts_before_sentence:
            self._said_position = None
            return self._texts_before_sentence.pop(0)
        if self.is_at_the_end:
            self.stop()
            return LAST_WORDS
        said_position = self._position
        sentence = self._open_text().sentence(said_position)
        # The place moves on before the sentence is spoken, so "again" in the middle of a
        # sentence repeats that one.
        self._move_to(said_position + 1)
        self._said_position = said_position
        self._sentences_since_save += 1
        if self._sentences_since_save >= SENTENCES_BETWEEN_SAVES:
            self._save()
        return sentence

    # Helpers. The caller holds the lock.

    def _open_text(self) -> OpenBook:
        if self._text is None:
            raise RuntimeError("no book is open")
        return self._text

    def _read_from(self, position: int) -> None:
        self._move_to(position)
        self._read_now()

    def _read_now(self) -> None:
        self._state = _State.READING
        self._not_before = self._clock()
        self._changed.set()

    def _move_to(self, position: int) -> None:
        text = self._open_text()
        self._position = min(max(position, 0), text.end)
        self._said_position = None
        self._texts_before_sentence = self._heading_to_say()
        self._has_unsaved_place = True

    def _heading_to_say(self) -> list[str]:
        text = self._open_text()
        if not text.starts_chapter(self._position):
            return []
        heading = as_sentence(text.heading_at(self._position))
        # Many books repeat the heading as the first line of the chapter.
        if as_sentence(text.sentence(self._position)).lower() == heading.lower():
            return []
        return [heading]

    def _go_back_after_a_long_break(self) -> None:
        if self._wall_clock() - self._left_at > LONG_BREAK_SECONDS:
            self._move_to(self._position - SENTENCES_BACK_AFTER_LONG_BREAK)

    def _save(self) -> None:
        self._sentences_since_save = 0
        if self._text is None or not self._has_unsaved_place:
            return
        self._left_at = self._wall_clock()
        self._bookmarks.keep(
            self._text.book.path, self._text.place_of(self._position), self._left_at
        )
        self._has_unsaved_place = False


class InterruptingSpeaker:
    """Pauses the reading while Jarvia says something else."""

    def __init__(self, speaker: Speaker, reader: Reader) -> None:
        self._speaker = speaker
        self._reader = reader

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        with self._reader.interruption():
            self._speaker.say(text, mood)

    def prepare(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """Pass it on. Preparing makes no sound, so the reading goes on meanwhile."""
        if isinstance(self._speaker, PreparingSpeaker):
            self._speaker.prepare(text, mood)


class InterruptingBrain:
    """Pauses the reading from the question to the end of the answer.

    So the reader does not go on while the owner waits for an answer that takes long.
    """

    def __init__(self, brain: Brain, reader: Reader) -> None:
        self._brain = brain
        self._reader = reader

    def ask(self, text: str) -> Iterator[str]:
        with self._reader.interruption():
            yield from self._brain.ask(text)


def as_sentence(text: str) -> str:
    return text if text.endswith((".", "!", "?", "…")) else f"{text}."

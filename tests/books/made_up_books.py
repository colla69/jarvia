"""Made-up books, and a reader with fakes around it that a test moves by hand."""

import threading
from pathlib import Path

from fakes import FakeClock, FakeSpeaker
from jarvia.books.book import Book, Chapter
from jarvia.books.bookmarks import Bookmarks
from jarvia.books.commands import ReaderReflex
from jarvia.books.library import Library
from jarvia.books.reader import Reader


class MadeUpFormat:
    """Holds the chapters itself, so a test needs no book file."""

    suffix = ".made-up"

    def __init__(self, chapters):
        self._chapters = chapters

    def read_chapters(self, path):
        return self._chapters


def made_up_book(title, author, chapters):
    """`chapters` holds the paragraphs of each chapter under its title."""
    return Book(
        path=Path("/made-up") / f"{title}.made-up",
        title=title,
        author=author,
        book_format=MadeUpFormat(
            [Chapter(heading, tuple(paragraphs)) for heading, paragraphs in chapters.items()]
        ),
    )


VOYAGE = made_up_book(
    "The Made-Up Voyage",
    "Ada Example",
    {
        "The Harbour": ["One. Two. Three.", "Four. Five."],
        "The Sea": ["Six. Seven."],
        "The Island": ["Eight. Nine. Ten."],
    },
)


class ReaderDesk:
    """A reader without its thread. `read` does what the thread does, without any waiting."""

    def __init__(self, bookmarks_path, books=(VOYAGE,)):
        self.clock = FakeClock()
        self.wall_clock = FakeClock()
        self.speaker = FakeSpeaker()
        self.bookmarks_path = bookmarks_path
        self.library = Library(tuple(books))
        self.start_again()

    def start_again(self):
        """Forget everything that is not in the bookmark file, as after a restart of Jarvia."""
        speaking = threading.Lock()
        self.reader = Reader(
            self.speaker,
            speaking,
            Bookmarks(self.bookmarks_path),
            clock=self.clock,
            wall_clock=self.wall_clock,
        )
        self.reflex = ReaderReflex(self.reader, lambda: self.library, self.speaker, speaking)

    def read(self, count):
        """Let the reader say up to `count` texts, and return them."""
        spoken_before = len(self.speaker.spoken)
        while len(self.speaker.spoken) < spoken_before + count:
            seconds = self.reader.read_next()
            if seconds is None:
                break
            self.clock.now += seconds
        return self.speaker.spoken[spoken_before:]

    def reply_to(self, utterance):
        """What is said at once to a command, before the reading goes on."""
        spoken_before = len(self.speaker.spoken)
        assert self.reflex.handle(utterance)
        return self.speaker.spoken[spoken_before:]

    def start_voyage(self, sentences_read):
        """Read the title, the first heading and this many sentences of the first chapter."""
        assert self.reply_to("read the made-up voyage") == []
        self.read(2 + sentences_read)

"""Remembers the owner's place in every book, in one file of the helper folder."""

import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path

BOOKMARKS_NAME = "bookmarks.json"

logger = logging.getLogger(__name__)

# A newer Jarvia that stores other things in the file raises this.
_VERSION = 1


@dataclass(frozen=True)
class Place:
    """The next sentence to read. Both numbers count from 0, the sentence within its chapter."""

    chapter: int
    sentence: int


@dataclass(frozen=True)
class Bookmark:
    place: Place
    left_at: float
    """When the owner stopped there, in seconds since 1970."""


@dataclass(frozen=True)
class NamedMark:
    """A place that the owner asked to remember."""

    name: str
    date: str
    book_path: Path
    place: Place


class Bookmarks:
    """The places in all books. Each change is written to the file at once.

    A file that cannot be written is logged, and the reading goes on.

    Example:
        bookmarks = Bookmarks(helper_folder / "bookmarks.json")
        bookmarks.keep(book.path, Place(chapter=2, sentence=14), left_at=time.time())
        bookmarks.of(book.path).place  # Place(chapter=2, sentence=14)
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._last_book: Path | None = None
        self._bookmark_by_book: dict[Path, Bookmark] = {}
        self._marks: list[NamedMark] = []
        self._speed_in_percent = 100
        self._load()

    @property
    def last_book(self) -> Path | None:
        return self._last_book

    @property
    def newest_mark(self) -> NamedMark | None:
        return self._marks[-1] if self._marks else None

    @property
    def speed_in_percent(self) -> int:
        return self._speed_in_percent

    def of(self, book_path: Path) -> Bookmark | None:
        return self._bookmark_by_book.get(book_path)

    def keep(self, book_path: Path, place: Place, left_at: float) -> None:
        self._last_book = book_path
        self._bookmark_by_book[book_path] = Bookmark(place, left_at)
        self._write()

    def add_mark(self, mark: NamedMark) -> None:
        self._marks.append(mark)
        self._write()

    def keep_speed(self, percent: int) -> None:
        self._speed_in_percent = percent
        self._write()

    def _load(self) -> None:
        try:
            self._take_from(json.loads(self._path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return
        except OSError as error:
            logger.error("bookmarks_not_read: %s", error)
            self._set_file_aside()
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            logger.error("bookmarks_broken: %s: %r", self._path, error)
            self._set_file_aside()

    def _take_from(self, content: dict) -> None:
        if content["version"] != _VERSION:
            raise ValueError(f"unknown version {content['version']}")
        bookmark_by_book = {
            Path(path): Bookmark(_place(entry), float(entry["left_at"]))
            for path, entry in content["books"].items()
        }
        marks = [
            NamedMark(str(entry["name"]), str(entry["date"]), Path(entry["book"]), _place(entry))
            for entry in content["marks"]
        ]
        last_book = Path(content["last_book"]) if content["last_book"] is not None else None
        # Taken over only here, so a file that is broken near its end leaves nothing behind.
        self._speed_in_percent = int(content["speed_in_percent"])
        self._last_book = last_book
        self._bookmark_by_book = bookmark_by_book
        self._marks = marks

    def _set_file_aside(self) -> None:
        """The next write would replace the file, and the owner may still want to repair it."""
        try:
            os.replace(self._path, self._path.with_name(self._path.name + ".broken"))
        except OSError as error:
            logger.error("broken_bookmarks_not_set_aside: %s", error)

    def _write(self) -> None:
        content = {
            "version": _VERSION,
            "last_book": None if self._last_book is None else str(self._last_book),
            "speed_in_percent": self._speed_in_percent,
            "books": {
                str(path): {**asdict(bookmark.place), "left_at": bookmark.left_at}
                for path, bookmark in self._bookmark_by_book.items()
            },
            "marks": [
                {
                    "name": mark.name,
                    "date": mark.date,
                    "book": str(mark.book_path),
                    **asdict(mark.place),
                }
                for mark in self._marks
            ],
        }
        unfinished_path = self._path.with_name(self._path.name + ".new")
        try:
            unfinished_path.write_text(json.dumps(content, indent=1), encoding="utf-8")
            # The rename replaces the old file at once, so a crash never leaves half a file.
            os.replace(unfinished_path, self._path)
        except OSError as error:
            logger.error("bookmarks_not_written: %s", error)


def _place(entry: dict) -> Place:
    place = Place(int(entry["chapter"]), int(entry["sentence"]))
    if place.chapter < 0 or place.sentence < 0:
        raise ValueError("a place counts from 0")
    return place

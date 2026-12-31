"""A book, its chapters, and the interface that each book format implements."""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvia.books.sentences import sentences_in

logger = logging.getLogger(__name__)

PROTECTED_BOOK = "This book is copy protected, so I cannot read it."
SCANNED_BOOK = "This book is a scan without text, so I cannot read it yet."
# A PDF or DjVu whose first pages give fewer characters than this holds only pictures of pages.
SCAN_PAGES = 20
SCAN_CHARACTERS = 200


class UnreadableBook(Exception):
    """A file cannot be read as a book. The message says why, in words for the log."""


class RefusedBook(UnreadableBook):
    """Jarvia knows why it cannot read the book. The message is a sentence to say to the owner."""


@dataclass(frozen=True)
class BookDetails:
    """What the list of books needs, read without the whole book."""

    title: str
    author: str
    note: str = ""
    """Said after the title in a list, such as for a book that cannot be read aloud."""


@dataclass(frozen=True)
class Chapter:
    """`paragraphs` are clean for speech. A chapter without a title has the title ""."""

    title: str
    paragraphs: tuple[str, ...]

    def sentences(self) -> list[str]:
        # A sentence never runs over the end of its paragraph, such as a heading without a stop.
        return [sentence for paragraph in self.paragraphs for sentence in sentences_in(paragraph)]


class BookFormat(Protocol):
    """One kind of book file. A new format is a new module with a class like this."""

    extensions: tuple[str, ...]
    """The ends of the file names, in lower case, such as ".epub" or ".fb2.zip"."""

    preference: int
    """When a book exists in several formats, the format with the smallest number is opened."""

    def read_details(self, path: Path) -> BookDetails:
        """Raise `UnreadableBook` if the file is not a book of this format."""
        ...

    def read_chapters(self, path: Path) -> list[Chapter]:
        """The chapters in reading order, without front matter. Raise `UnreadableBook`."""
        ...


@dataclass(frozen=True)
class Book:
    """A book of the library. Its file is opened only when its chapters are needed."""

    path: Path
    title: str
    author: str
    book_format: BookFormat
    note: str = ""

    def chapters(self) -> list[Chapter]:
        """Raise `UnreadableBook`, whatever goes wrong in the reader of the format."""
        try:
            return self.book_format.read_chapters(self.path)
        except UnreadableBook:
            raise
        except Exception as error:
            logger.warning("Could not open the book %s", self.path, exc_info=True)
            raise UnreadableBook(f"the book cannot be read: {error}") from error


# Only a small letter after the line break shows that the word goes on, as in "on-\nward".
_HYPHEN_IN_BROKEN_WORD = re.compile(r"(?<=\w)-[ \t]*\n\s*(?=[a-zß-ÿ])")
# Before a capital letter, the hyphen belongs to a name such as "Sample-City".
_HYPHEN_AT_LINE_END = re.compile(r"(?<=\w)-[ \t]*\n\s*")
_FOOTNOTE_MARKER = re.compile(r"\[(?:\d{1,4}|\*+)\]")


def clean_for_speech(text: str) -> str:
    """One paragraph without footnote markers, broken words or extra whitespace."""
    text = _HYPHEN_IN_BROKEN_WORD.sub("", text)
    text = _HYPHEN_AT_LINE_END.sub("-", text)
    text = _FOOTNOTE_MARKER.sub("", text)
    return " ".join(text.split())


def clean_paragraphs(texts: list[str]) -> tuple[str, ...]:
    cleaned = (clean_for_speech(text) for text in texts)
    return tuple(paragraph for paragraph in cleaned if paragraph)

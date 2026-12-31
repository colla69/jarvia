"""A book in a PDF file, read with `pypdf`.

The chapters come from the outline of the document where it has one. Otherwise each chapter
is 20 pages. A line that repeats at the top or the bottom of most pages, such as the title of
the book or a page number, is left out.
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from jarvia.books.book import (
    PROTECTED_BOOK,
    SCAN_CHARACTERS,
    SCAN_PAGES,
    SCANNED_BOOK,
    BookDetails,
    Chapter,
    RefusedBook,
    UnreadableBook,
    clean_paragraphs,
)

EXTENSIONS = (".pdf",)
PAGES_PER_CHAPTER = 20
# A header or footer is on more than half of the pages, and only a book of a few pages has
# too few pages to tell.
_FEWEST_PAGES_FOR_HEADERS = 3
_PAGE_NUMBER = re.compile(r"(?i:page\s+)?[-–]?\s*\d{1,4}\s*[-–]?(?:\s*(?:of|/)\s*\d{1,4})?")
_DIGITS = re.compile(r"\d+")
# pypdf raises many kinds of errors for a broken file, not only its own.
_BROKEN_FILE_ERRORS = (PyPdfError, ValueError, KeyError, TypeError, IndexError, AttributeError)


class PdfFormat:
    extensions = EXTENSIONS
    preference = 9

    def read_details(self, path: Path) -> BookDetails:
        reader = _open(path)
        if reader.is_encrypted:
            # The details of a locked file are locked too. Opening it is left to `read_chapters`.
            return BookDetails(title=path.stem, author="")
        try:
            metadata = reader.metadata
            title = (metadata.title if metadata else None) or ""
            author = (metadata.author if metadata else None) or ""
        except _BROKEN_FILE_ERRORS:
            title, author = "", ""
        title = " ".join(title.split())
        return BookDetails(title=title or path.stem, author=" ".join(author.split()))

    def read_chapters(self, path: Path) -> list[Chapter]:
        reader = _open(path)
        if reader.is_encrypted and not _opens_without_password(reader):
            raise RefusedBook(PROTECTED_BOOK)
        try:
            pages = [page.extract_text() or "" for page in reader.pages]
            starts = _outline_starts(reader)
        except _BROKEN_FILE_ERRORS as error:
            raise UnreadableBook(f"not a readable PDF: {error}") from error
        if _is_scan(pages):
            raise RefusedBook(SCANNED_BOOK)
        page_lines = _without_headers_and_footers([page.splitlines() for page in pages])
        if not starts:
            starts = _every_twenty_pages(len(pages))
        chapters = []
        for start, end in zip(starts, [*starts[1:], _ChapterStart(len(pages), "")], strict=False):
            # A PDF does not mark its paragraphs, so the chapter is one paragraph. The lines are
            # joined first, so that a word split at the end of a page is joined too.
            text = "\n".join(line for lines in page_lines[start.page : end.page] for line in lines)
            paragraphs = clean_paragraphs([text])
            if paragraphs:
                chapters.append(Chapter(start.title, paragraphs))
        return chapters


BOOK_FORMAT = PdfFormat


@dataclass(frozen=True)
class _ChapterStart:
    page: int
    """Counted from 0."""
    title: str


def _open(path: Path) -> PdfReader:
    try:
        return PdfReader(path)
    except _BROKEN_FILE_ERRORS as error:
        raise UnreadableBook(f"not a readable PDF: {error}") from error
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror or error}") from error


def _opens_without_password(reader: PdfReader) -> bool:
    """A PDF that only forbids printing or copying opens with an empty password, as in a viewer.

    A PDF that needs a password stays closed: Jarvia never tries to get around one.
    """
    try:
        return bool(reader.decrypt(""))
    except _BROKEN_FILE_ERRORS:
        # pypdf raises DependencyError, a PyPdfError, when it lacks the code for the cipher.
        return False


def _is_scan(pages: list[str]) -> bool:
    characters = sum(len("".join(page.split())) for page in pages[:SCAN_PAGES])
    return characters < SCAN_CHARACTERS


def _outline_starts(reader: PdfReader) -> list[_ChapterStart]:
    """The top entries of the outline, in page order. Nested entries are parts of a chapter."""
    starts = {}
    for entry in reader.outline:
        if isinstance(entry, list):
            continue
        try:
            page = reader.get_destination_page_number(entry)
        except _BROKEN_FILE_ERRORS:
            continue
        if page is not None and page >= 0:
            starts.setdefault(page, " ".join(str(entry.title or "").split()))
    ordered = [_ChapterStart(page, title) for page, title in sorted(starts.items())]
    if ordered and ordered[0].page > 0:
        # The pages before the first entry, such as a preface without an entry.
        ordered.insert(0, _ChapterStart(0, ""))
    return ordered


def _every_twenty_pages(page_count: int) -> list[_ChapterStart]:
    return [
        _ChapterStart(first, f"Pages {first + 1} to {min(first + PAGES_PER_CHAPTER, page_count)}")
        for first in range(0, page_count, PAGES_PER_CHAPTER)
    ]


def _without_headers_and_footers(page_lines: list[list[str]]) -> list[list[str]]:
    pages = [[line.strip() for line in lines if line.strip()] for lines in page_lines]
    pages = [_without_page_number_lines(lines) for lines in pages]
    if len(pages) < _FEWEST_PAGES_FOR_HEADERS:
        return pages
    for position in (0, -1):
        # The page number inside a header, as in "The Book 12", changes on every page.
        counts = Counter(_line_pattern(lines[position]) for lines in pages if lines)
        repeated = {pattern for pattern, count in counts.items() if count > len(pages) / 2}
        pages = [
            _without_line_at(lines, position)
            if lines and _line_pattern(lines[position]) in repeated
            else lines
            for lines in pages
        ]
    # A page number between the running title and the text is at the edge of the page only now.
    return [_without_page_number_lines(lines) for lines in pages]


def _without_page_number_lines(lines: list[str]) -> list[str]:
    while lines and _PAGE_NUMBER.fullmatch(lines[0]):
        lines = lines[1:]
    while lines and _PAGE_NUMBER.fullmatch(lines[-1]):
        lines = lines[:-1]
    return lines


def _line_pattern(line: str) -> str:
    return _DIGITS.sub("#", " ".join(line.casefold().split()))


def _without_line_at(lines: list[str], position: int) -> list[str]:
    return lines[1:] if position == 0 else lines[:-1]

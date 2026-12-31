"""A book in a plain text file, such as one from Project Gutenberg."""

import re
from pathlib import Path

from jarvia.books.book import BookDetails, Chapter, UnreadableBook, clean_paragraphs

_NUMBER_WORDS = (
    "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
    "fifteen|sixteen|seventeen|eighteen|nineteen|twenty"
)
# The Roman numbers are capitals only: "Book did" is no heading. A heading is short.
_CHAPTER_HEADING = re.compile(
    rf"(?i:chapter|part|book)\s+(?:\d+|[IVXLC]+|(?i:{_NUMBER_WORDS}))\b.{{0,60}}"
    r"|(?i:prologue|epilogue)\b.{0,60}"
    r"|[IVXLC]+\.?"
)
_PAGE_NUMBER = re.compile(r"(?i:page\s+)?[-–]?\s*\d{1,4}\s*[-–]?")
_AUTHOR_LINE = re.compile(r"(?i:author):\s*(.+)")
# A Project Gutenberg file names its author near the top.
_LINES_WITH_AUTHOR = 40


class PlainTextFormat:
    suffix = ".txt"

    def read_details(self, path: Path) -> BookDetails:
        lines = _read_lines(path)
        for line in lines[:_LINES_WITH_AUTHOR]:
            if author := _AUTHOR_LINE.fullmatch(line.strip()):
                return BookDetails(title=path.stem, author=author[1].strip())
        return BookDetails(title=path.stem, author="")

    def read_chapters(self, path: Path) -> list[Chapter]:
        chapters: list[Chapter] = []
        title = ""
        paragraphs: list[str] = []
        unfinished_paragraph: list[str] = []
        for line in [*_read_lines(path), ""]:
            stripped = line.strip()
            starts_paragraph = not unfinished_paragraph
            if starts_paragraph and _CHAPTER_HEADING.fullmatch(stripped):
                chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
                title, paragraphs = stripped, []
            elif not stripped and unfinished_paragraph:
                paragraphs.append("\n".join(unfinished_paragraph))
                unfinished_paragraph = []
            elif stripped and not _PAGE_NUMBER.fullmatch(stripped):
                unfinished_paragraph.append(stripped)
        chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
        return [chapter for chapter in chapters if chapter.paragraphs]


def _read_lines(path: Path) -> list[str]:
    try:
        content = path.read_bytes()
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror}") from error
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Older books are often in Latin-1, and every byte has a meaning there.
        text = content.decode("latin-1")
    return text.splitlines()

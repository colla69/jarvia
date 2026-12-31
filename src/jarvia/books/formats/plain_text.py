"""A book in a plain text file, such as one from Project Gutenberg, or in Markdown."""

import re
from collections.abc import Callable
from pathlib import Path

from jarvia.books.book import BookDetails, Chapter, UnreadableBook, clean_paragraphs

EXTENSIONS = (".txt", ".text", ".md")
_MARKDOWN = ".md"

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

# Only the two top levels start a chapter. A lower heading is a section inside it.
_MARKDOWN_CHAPTER_HEADING = re.compile(r"#{1,2}\s+(.+?)\s*#*")
_MARKDOWN_HEADING_MARKS = re.compile(r"^#{3,6}\s+")
_MARKDOWN_CODE_FENCE = re.compile(r"(?:```|~~~).*")
_MARKDOWN_RULE = re.compile(r"(?:[-*_]\s*){3,}")
_MARKDOWN_LINE_START = re.compile(r"^(?:>\s*)+|^(?:[-*+]|\d{1,3}[.)])\s+")
_MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# Stars, underscores and backticks that mark emphasis or code, but not one inside a word.
_MARKDOWN_EMPHASIS = re.compile(r"(?<!\w)[*_`]+|[*_`]+(?!\w)")

HeadingTitle = Callable[[str], str | None]
"""The title of the chapter that a line starts, or None for a line that starts no chapter."""


class PlainTextFormat:
    extensions = EXTENSIONS
    preference = 7

    def read_details(self, path: Path) -> BookDetails:
        lines = read_text_lines(path)
        for line in lines[:_LINES_WITH_AUTHOR]:
            if author := _AUTHOR_LINE.fullmatch(line.strip()):
                return BookDetails(title=path.stem, author=author[1].strip())
        return BookDetails(title=path.stem, author="")

    def read_chapters(self, path: Path) -> list[Chapter]:
        lines = read_text_lines(path)
        if path.suffix.lower() == _MARKDOWN:
            return chapters_from_lines(_without_markdown_marks(lines), _markdown_heading_title)
        return chapters_from_lines(lines, plain_heading_title)


BOOK_FORMAT = PlainTextFormat


def plain_heading_title(line: str) -> str | None:
    """A line such as "Chapter 3", "CHAPTER III.", "Part One", "Prologue" or a Roman number."""
    return line if _CHAPTER_HEADING.fullmatch(line) else None


def chapters_from_lines(lines: list[str], heading_title: HeadingTitle) -> list[Chapter]:
    """A blank line ends a paragraph. A heading line before a paragraph starts a chapter."""
    chapters: list[Chapter] = []
    title = ""
    paragraphs: list[str] = []
    unfinished_paragraph: list[str] = []
    for line in [*lines, ""]:
        stripped = line.strip()
        starts_paragraph = not unfinished_paragraph
        new_title = heading_title(stripped) if starts_paragraph and stripped else None
        if new_title is not None:
            chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
            title, paragraphs = new_title, []
        elif not stripped and unfinished_paragraph:
            paragraphs.append("\n".join(unfinished_paragraph))
            unfinished_paragraph = []
        elif stripped and not _PAGE_NUMBER.fullmatch(stripped):
            unfinished_paragraph.append(stripped)
    chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
    return [chapter for chapter in chapters if chapter.paragraphs]


def read_text_lines(path: Path) -> list[str]:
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


def _markdown_heading_title(line: str) -> str | None:
    heading = _MARKDOWN_CHAPTER_HEADING.fullmatch(line)
    return _without_inline_marks(heading[1]) if heading else None


def _without_markdown_marks(lines: list[str]) -> list[str]:
    """The lines as plain text. Chapter headings keep their "#", so that they are found."""
    plain_lines = []
    is_in_code = False
    for line in lines:
        stripped = line.strip()
        if _MARKDOWN_CODE_FENCE.fullmatch(stripped):
            # Code is not read aloud, and it ends the paragraph before it.
            is_in_code = not is_in_code
            plain_lines.append("")
        elif is_in_code or _MARKDOWN_RULE.fullmatch(stripped):
            plain_lines.append("")
        elif _MARKDOWN_CHAPTER_HEADING.fullmatch(stripped):
            plain_lines.append(stripped)
        else:
            text = _MARKDOWN_HEADING_MARKS.sub("", stripped)
            plain_lines.append(_without_inline_marks(_MARKDOWN_LINE_START.sub("", text)))
    return plain_lines


def _without_inline_marks(text: str) -> str:
    text = _MARKDOWN_IMAGE.sub("", text)
    text = _MARKDOWN_LINK.sub(r"\1", text)
    return _MARKDOWN_EMPHASIS.sub("", text)

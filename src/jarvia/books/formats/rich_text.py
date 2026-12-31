"""A book in a rich text file. It is one chapter, unless a line looks like a chapter heading."""

import re
from pathlib import Path

from striprtf.striprtf import rtf_to_text

from jarvia.books.book import BookDetails, Chapter, UnreadableBook
from jarvia.books.formats.plain_text import chapters_from_lines, plain_heading_title

EXTENSIONS = (".rtf",)
_INFO_FIELD = r"\{{\\{field}\s+([^{{}}]*)\}}"
_TITLE = re.compile(_INFO_FIELD.format(field="title"))
_AUTHOR = re.compile(_INFO_FIELD.format(field="author"))
_CODEPAGE = re.compile(r"\\ansicpg\d+")


class RichTextFormat:
    extensions = EXTENSIONS
    preference = 8

    def read_details(self, path: Path) -> BookDetails:
        source = _read_source(path)
        return BookDetails(
            title=_info_text(source, _TITLE) or path.stem,
            author=_info_text(source, _AUTHOR),
        )

    def read_chapters(self, path: Path) -> list[Chapter]:
        text = _decoded(_read_source(path))
        # Each line of the text is a paragraph of the file.
        lines = [part for line in text.splitlines() for part in (line, "")]
        return chapters_from_lines(lines, plain_heading_title)


BOOK_FORMAT = RichTextFormat


def _info_text(source: str, field: re.Pattern[str]) -> str:
    """The text of a field of the info group, which `rtf_to_text` leaves out of a whole file."""
    match = field.search(source)
    if match is None:
        return ""
    # The code page at the start of the file says which letters the codes stand for.
    codepage = _CODEPAGE.search(source)
    start = codepage[0] if codepage else ""
    return " ".join(_decoded(rf"{{\rtf1{start} {match[1]}}}").split())


def _decoded(source: str) -> str:
    try:
        text = rtf_to_text(source, errors="replace")
    except (ValueError, IndexError) as error:
        raise UnreadableBook(f"not a readable rich text file: {error}") from error
    # Rich text writes a letter such as an emoji as two halves, which are no text on their own.
    return text.encode("utf-16", "surrogatepass").decode("utf-16", errors="replace")


def _read_source(path: Path) -> str:
    try:
        content = path.read_bytes()
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror}") from error
    if not content.lstrip().startswith(b"{\\rtf"):
        raise UnreadableBook("not a readable rich text file")
    # The file itself is plain ASCII. Other letters are written as codes inside it.
    return content.decode("latin-1")

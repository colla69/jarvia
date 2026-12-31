"""A book in an OpenDocument text file. A heading of level 1 or 2 starts a chapter."""

import zipfile
from pathlib import Path
from xml.etree import ElementTree

from jarvia.books.book import (
    PROTECTED_BOOK,
    BookDetails,
    Chapter,
    RefusedBook,
    UnreadableBook,
    clean_paragraphs,
)
from jarvia.books.formats._office import is_password_file, open_office_file, read_xml, text_of

EXTENSIONS = (".odt",)

_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_META = "{urn:oasis:names:tc:opendocument:xmlns:meta:1.0}"
_MANIFEST = "{urn:oasis:names:tc:opendocument:xmlns:manifest:1.0}"
_DUBLIN_CORE = "{http://purl.org/dc/elements/1.1/}"
_LOWEST_CHAPTER_LEVEL = 2
# Footnotes, comments and the text that the writer deleted are not read aloud.
_UNSPOKEN_TAGS = frozenset({f"{_TEXT}note", f"{_OFFICE}annotation", f"{_TEXT}tracked-changes"})
_SPACE_TAGS = frozenset({f"{_TEXT}s", f"{_TEXT}tab", f"{_TEXT}line-break"})


class OpenDocumentFormat:
    extensions = EXTENSIONS
    preference = 6

    def read_details(self, path: Path) -> BookDetails:
        if is_password_file(path):
            return BookDetails(title=path.stem, author="")
        with open_office_file(path) as archive:
            # The title and the author of an encrypted document are encrypted too.
            meta = None if _is_encrypted(archive) else read_xml(archive, "meta.xml")
        if meta is None:
            return BookDetails(title=path.stem, author="")
        title = text_of(meta.find(f".//{_DUBLIN_CORE}title"))
        author = text_of(meta.find(f".//{_DUBLIN_CORE}creator")) or text_of(
            meta.find(f".//{_META}initial-creator")
        )
        return BookDetails(title=title or path.stem, author=author)

    def read_chapters(self, path: Path) -> list[Chapter]:
        if is_password_file(path):
            raise RefusedBook(PROTECTED_BOOK)
        with open_office_file(path) as archive:
            if _is_encrypted(archive):
                raise RefusedBook(PROTECTED_BOOK)
            content = read_xml(archive, "content.xml")
        if content is None:
            raise UnreadableBook("not a readable document: it holds no text")
        chapters = []
        title = ""
        paragraphs: list[str] = []
        for block in _blocks(content):
            text = _spoken_text(block)
            if _is_chapter_heading(block) and text.strip():
                chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
                title, paragraphs = " ".join(text.split()), []
            paragraphs.append(text)
        chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
        return [chapter for chapter in chapters if chapter.paragraphs]


BOOK_FORMAT = OpenDocumentFormat


def _is_encrypted(archive: zipfile.ZipFile) -> bool:
    manifest = read_xml(archive, "META-INF/manifest.xml")
    return manifest is not None and manifest.find(f".//{_MANIFEST}encryption-data") is not None


def _blocks(element: ElementTree.Element) -> list[ElementTree.Element]:
    """The headings and paragraphs in reading order, without the ones that are not spoken."""
    blocks = []
    for child in element:
        if child.tag in {f"{_TEXT}h", f"{_TEXT}p"}:
            blocks.append(child)
        elif child.tag not in _UNSPOKEN_TAGS:
            blocks.extend(_blocks(child))
    return blocks


def _is_chapter_heading(block: ElementTree.Element) -> bool:
    if block.tag != f"{_TEXT}h":
        return False
    level = block.get(f"{_TEXT}outline-level", "1")
    return level.isdigit() and int(level) <= _LOWEST_CHAPTER_LEVEL


def _spoken_text(element: ElementTree.Element) -> str:
    parts = [element.text or ""]
    for child in element:
        if child.tag in _SPACE_TAGS:
            parts.append(" ")
        elif child.tag not in _UNSPOKEN_TAGS:
            parts.append(_spoken_text(child))
        parts.append(child.tail or "")
    return "".join(parts)

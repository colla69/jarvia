"""A book in a Word file. A paragraph in a style "Heading 1" or "Heading 2" starts a chapter."""

from collections.abc import Iterator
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

EXTENSIONS = (".docx",)

_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DUBLIN_CORE = "{http://purl.org/dc/elements/1.1/}"
# A second copy of a text box or drawing, for old versions of Word.
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
# Word stores the English name of a built-in style in every language, such as "heading 1".
_CHAPTER_STYLE_NAMES = frozenset({"heading 1", "heading 2"})


class WordFormat:
    extensions = EXTENSIONS
    preference = 5

    def read_details(self, path: Path) -> BookDetails:
        if is_password_file(path):
            return BookDetails(title=path.stem, author="")
        with open_office_file(path) as archive:
            core = read_xml(archive, "docProps/core.xml")
        if core is None:
            return BookDetails(title=path.stem, author="")
        title = text_of(core.find(f"{_DUBLIN_CORE}title"))
        author = text_of(core.find(f"{_DUBLIN_CORE}creator"))
        return BookDetails(title=title or path.stem, author=author)

    def read_chapters(self, path: Path) -> list[Chapter]:
        if is_password_file(path):
            raise RefusedBook(PROTECTED_BOOK)
        with open_office_file(path) as archive:
            document = read_xml(archive, "word/document.xml")
            styles = read_xml(archive, "word/styles.xml")
        if document is None:
            raise UnreadableBook("not a readable document: it holds no text")
        chapter_styles = _chapter_style_ids(styles)
        chapters = []
        title = ""
        paragraphs: list[str] = []
        for paragraph in _paragraphs(document):
            text = _paragraph_text(paragraph)
            if _style_of(paragraph) in chapter_styles and text.strip():
                chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
                title, paragraphs = " ".join(text.split()), []
            paragraphs.append(text)
        chapters.append(Chapter(title, clean_paragraphs(paragraphs)))
        return [chapter for chapter in chapters if chapter.paragraphs]


BOOK_FORMAT = WordFormat


def _chapter_style_ids(styles: ElementTree.Element | None) -> set[str]:
    if styles is None:
        return set()
    return {
        style.get(f"{_WORD}styleId", "")
        for style in styles.iter(f"{_WORD}style")
        if (name := style.find(f"{_WORD}name")) is not None
        and (name.get(f"{_WORD}val") or "").lower() in _CHAPTER_STYLE_NAMES
    }


def _style_of(paragraph: ElementTree.Element) -> str:
    style = paragraph.find(f"{_WORD}pPr/{_WORD}pStyle")
    return "" if style is None else style.get(f"{_WORD}val", "")


def _paragraphs(element: ElementTree.Element) -> Iterator[ElementTree.Element]:
    """The paragraphs in reading order. The ones in a text box follow the one that holds it."""
    for child in element:
        if child.tag == _FALLBACK:
            continue
        if child.tag == f"{_WORD}p":
            yield child
        yield from _paragraphs(child)


def _paragraph_text(element: ElementTree.Element) -> str:
    """The text of a paragraph, without the paragraphs of a text box inside it."""
    parts = []
    for child in element:
        if child.tag == f"{_WORD}t":
            parts.append(child.text or "")
        elif child.tag in {f"{_WORD}tab", f"{_WORD}br"}:
            parts.append(" ")
        elif child.tag not in {f"{_WORD}p", _FALLBACK}:
            parts.append(_paragraph_text(child))
    return "".join(parts)

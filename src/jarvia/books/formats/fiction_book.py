"""A book in FictionBook 2, an XML file, or in a zip file that holds one.

The first `body` holds the text. Each `section` directly in it is a chapter. A later `body`
holds the notes, which are not read aloud.
"""

import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree

from jarvia.books.book import BookDetails, Chapter, UnreadableBook, clean_paragraphs
from jarvia.books.formats._office import text_of

EXTENSIONS = (".fb2", ".fb2.zip")
_ZIPPED = ".fb2.zip"
_FB2 = "{http://www.gribuser.ru/xml/fictionbook/2.0}"
# A paragraph, a line of a poem, a heading inside a chapter, and the name under a quote or poem.
_TEXT_TAGS = frozenset({f"{_FB2}p", f"{_FB2}v", f"{_FB2}subtitle", f"{_FB2}text-author"})


class FictionBookFormat:
    extensions = EXTENSIONS
    preference = 3

    def read_details(self, path: Path) -> BookDetails:
        book = _read_book(path)
        title_info = book.find(f"{_FB2}description/{_FB2}title-info")
        if title_info is None:
            return BookDetails(title=_name_without_extension(path), author="")
        title = text_of(title_info.find(f"{_FB2}book-title"))
        author = title_info.find(f"{_FB2}author")
        author_name = ""
        if author is not None:
            parts = ("first-name", "middle-name", "last-name")
            author_name = " ".join(
                filter(None, (text_of(author.find(f"{_FB2}{part}")) for part in parts))
            )
        return BookDetails(title=title or _name_without_extension(path), author=author_name)

    def read_chapters(self, path: Path) -> list[Chapter]:
        body = _read_book(path).find(f"{_FB2}body")
        if body is None:
            return []
        sections = body.findall(f"{_FB2}section") or [body]
        chapters = []
        for section in sections:
            title = section.find(f"{_FB2}title")
            title_paragraphs = set() if title is None else set(title.iter(f"{_FB2}p"))
            paragraphs = clean_paragraphs(
                [
                    "".join(paragraph.itertext())
                    for paragraph in section.iter()
                    if paragraph.tag in _TEXT_TAGS and paragraph not in title_paragraphs
                ]
            )
            if paragraphs:
                chapters.append(Chapter(text_of(title), paragraphs))
        return chapters


BOOK_FORMAT = FictionBookFormat


def _read_book(path: Path) -> ElementTree.Element:
    try:
        if path.name.lower().endswith(_ZIPPED):
            with zipfile.ZipFile(path) as archive:
                names = [name for name in archive.namelist() if name.lower().endswith(".fb2")]
                if not names:
                    raise UnreadableBook("not a readable FictionBook: the zip holds no book")
                content = archive.read(names[0])
        else:
            content = path.read_bytes()
        return ElementTree.fromstring(content)
    # zipfile raises NotImplementedError for an unknown compression and RuntimeError for an
    # encrypted file. ElementTree raises ValueError for a multi-byte encoding and LookupError for
    # an unknown one.
    except (
        zipfile.BadZipFile,
        ElementTree.ParseError,
        ValueError,
        LookupError,
        zlib.error,
        EOFError,
        NotImplementedError,
        RuntimeError,
    ) as error:
        raise UnreadableBook(f"not a readable FictionBook: {error}") from error
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror or error}") from error


def _name_without_extension(path: Path) -> str:
    return path.name[: -len(_ZIPPED)] if path.name.lower().endswith(_ZIPPED) else path.stem

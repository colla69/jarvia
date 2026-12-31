"""A book in an EPUB file, read with the standard library only.

An EPUB is a zip file. `META-INF/container.xml` names the package file, which holds the title,
the author, the list of files and their reading order. The table of contents is a navigation
page in EPUB 3 and an NCX file in EPUB 2.
"""

import posixpath
import re
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urldefrag
from xml.etree import ElementTree

from jarvia.books.book import (
    PROTECTED_BOOK,
    BookDetails,
    Chapter,
    RefusedBook,
    UnreadableBook,
    clean_paragraphs,
)

_CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
_PACKAGE = "{http://www.idpf.org/2007/opf}"
_DUBLIN_CORE = "{http://purl.org/dc/elements/1.1/}"
_NCX = "{http://www.daisy.org/z3986/2005/ncx/}"

# The kinds of front matter that an EPUB marks, in its guide or with `epub:type`.
_FRONT_MATTER_TYPES = frozenset({"toc", "copyright-page"})
# Content that is never read aloud, marked with `epub:type` or `role`.
_UNSPOKEN_TYPES = _FRONT_MATTER_TYPES | {
    "noteref",
    "pagebreak",
    "footnote",
    "footnotes",
    "endnote",
    "endnotes",
    "rearnote",
    "rearnotes",
    "doc-noteref",
    "doc-pagebreak",
    "doc-footnote",
    "doc-endnote",
    "doc-endnotes",
    "doc-toc",
}
_UNSPOKEN_TAGS = frozenset({"head", "script", "style", "svg", "math"})
_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "li", "blockquote", "section", "tr", "dd", "dt", "pre", "figcaption"}
    | {"h1", "h2", "h3", "h4", "h5", "h6"}
)
_TITLE_HEADINGS = frozenset({"h1", "h2", "h3"})
_CHAPTER_HEADINGS = frozenset({"h1", "h2"})
# These tags have no end tag in HTML.
_VOID_TAGS = frozenset({"br", "img", "hr", "meta", "link", "input", "col", "area", "wbr"})
# A raised mark such as "1" or "*" after a word is a footnote, not part of the text.
_FOOTNOTE_MARK = re.compile(r"\W*\d{1,4}\W*|[*†‡]+")


EXTENSIONS = (".epub",)

# Fonts are often scrambled so that they cannot be copied out of the book. Text is still plain.
_FONT_SCRAMBLING = frozenset(
    {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}
)
_ENCRYPTION_FILE = "META-INF/encryption.xml"
_ENCRYPTION_METHOD = "{http://www.w3.org/2001/04/xmlenc#}EncryptionMethod"


class EpubFormat:
    extensions = EXTENSIONS
    preference = 1

    def read_details(self, path: Path) -> BookDetails:
        with _open_epub(path) as epub:
            package = _Package.read(epub)
        return BookDetails(title=package.title or path.stem, author=package.author)

    def read_chapters(self, path: Path) -> list[Chapter]:
        with _open_epub(path) as epub:
            if _is_copy_protected(epub):
                raise RefusedBook(PROTECTED_BOOK)
            package = _Package.read(epub)
            titles_from_contents = package.titles_from_contents(epub)
            chapters = []
            for page_path in package.reading_order:
                page = _Page.read(epub, page_path)
                if page.paragraphs:
                    title = titles_from_contents.get(page_path, page.first_heading)
                    chapters.append(Chapter(title, page.paragraphs))
        return chapters


BOOK_FORMAT = EpubFormat


def _is_copy_protected(epub: zipfile.ZipFile) -> bool:
    if _ENCRYPTION_FILE not in epub.namelist():
        return False
    encryption = ElementTree.fromstring(epub.read(_ENCRYPTION_FILE))
    return any(
        method.get("Algorithm") not in _FONT_SCRAMBLING
        for method in encryption.iter(_ENCRYPTION_METHOD)
    )


@contextmanager
def _open_epub(path: Path) -> Iterator[zipfile.ZipFile]:
    """Open the zip file, and turn every way in which it can be broken into `UnreadableBook`."""
    try:
        with zipfile.ZipFile(path) as epub:
            yield epub
    # zipfile raises zlib.error or EOFError for damaged data, NotImplementedError for an unknown
    # compression and RuntimeError for an encrypted file. ElementTree raises ValueError for a
    # multi-byte encoding and LookupError for an unknown one.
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
        raise UnreadableBook(f"not a readable EPUB: {error}") from error
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror or error}") from error


@dataclass(frozen=True)
class _Package:
    title: str
    author: str
    reading_order: tuple[str, ...]
    """The paths of the pages in the zip file, without the ones that are front matter."""
    navigation_page: str | None
    ncx_file: str | None

    @classmethod
    def read(cls, epub: zipfile.ZipFile) -> "_Package":
        container = ElementTree.fromstring(epub.read("META-INF/container.xml"))
        rootfile = container.find(f".//{_CONTAINER}rootfile")
        if rootfile is None or not rootfile.get("full-path"):
            raise UnreadableBook("not a readable EPUB: the container names no package file")
        package_path = rootfile.get("full-path")
        package = ElementTree.fromstring(epub.read(package_path))
        folder = posixpath.dirname(package_path)

        files_by_id = {}
        navigation_page = None
        for item in package.iter(f"{_PACKAGE}item"):
            file_path = _resolved(folder, item.get("href", ""))
            files_by_id[item.get("id")] = file_path
            if "nav" in item.get("properties", "").split():
                navigation_page = file_path

        spine = package.find(f"{_PACKAGE}spine")
        spine = spine if spine is not None else ElementTree.Element("spine")
        front_matter = {
            _resolved(folder, reference.get("href", ""))
            for reference in package.iter(f"{_PACKAGE}reference")
            if reference.get("type") in _FRONT_MATTER_TYPES
        }
        front_matter.add(navigation_page)
        reading_order = tuple(
            files_by_id[itemref.get("idref")]
            for itemref in spine.iter(f"{_PACKAGE}itemref")
            if itemref.get("linear") != "no"
            and itemref.get("idref") in files_by_id
            and files_by_id[itemref.get("idref")] not in front_matter
        )
        return cls(
            title=_first_text(package, f"{_DUBLIN_CORE}title"),
            author=_first_text(package, f"{_DUBLIN_CORE}creator"),
            reading_order=reading_order,
            navigation_page=navigation_page,
            ncx_file=files_by_id.get(spine.get("toc")),
        )

    def titles_from_contents(self, epub: zipfile.ZipFile) -> dict[str, str]:
        """The chapter title of each page that the table of contents names."""
        if self.navigation_page is not None:
            reader = _NavigationReader()
            reader.feed(_page_text(epub, self.navigation_page))
            links = reader.links
            folder = posixpath.dirname(self.navigation_page)
        elif self.ncx_file is not None:
            links = _ncx_links(ElementTree.fromstring(epub.read(self.ncx_file)))
            folder = posixpath.dirname(self.ncx_file)
        else:
            return {}
        titles: dict[str, str] = {}
        for href, title in links:
            # A page can hold several entries. Its first entry names the chapter.
            if title:
                titles.setdefault(_resolved(folder, href), title)
        return titles


def _resolved(folder: str, href: str) -> str:
    """The path in the zip file of a link that is relative to `folder`."""
    return posixpath.normpath(posixpath.join(folder, unquote(urldefrag(href).url)))


def _first_text(package: ElementTree.Element, tag: str) -> str:
    element = package.find(f".//{tag}")
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def _ncx_links(ncx: ElementTree.Element) -> list[tuple[str, str]]:
    links = []
    for point in ncx.iter(f"{_NCX}navPoint"):
        label = point.find(f"{_NCX}navLabel")
        content = point.find(f"{_NCX}content")
        if label is not None and content is not None:
            title = " ".join("".join(label.itertext()).split())
            links.append((content.get("src", ""), title))
    return links


def _page_text(epub: zipfile.ZipFile, page_path: str) -> str:
    return epub.read(page_path).decode("utf-8", errors="replace")


class _NavigationReader(HTMLParser):
    """Collects the links of the table of contents in an EPUB 3 navigation page."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._is_in_contents = False
        self._link_href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "nav":
            self._is_in_contents = "toc" in (attributes.get("epub:type") or "").split()
        elif tag == "a" and self._is_in_contents:
            self._link_href = attributes.get("href") or ""
            self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "nav":
            self._is_in_contents = False
        elif tag == "a" and self._link_href is not None:
            self.links.append((self._link_href, " ".join("".join(self._link_text).split())))
            self._link_href = None

    def handle_data(self, data: str) -> None:
        if self._link_href is not None:
            self._link_text.append(data)


@dataclass(frozen=True)
class _Page:
    paragraphs: tuple[str, ...]
    first_heading: str

    @classmethod
    def read(cls, epub: zipfile.ZipFile, page_path: str) -> "_Page":
        reader = PageReader()
        reader.feed(_page_text(epub, page_path))
        reader.close()
        return cls(clean_paragraphs(reader.paragraphs), reader.first_heading)


@dataclass
class _OpenTag:
    name: str
    is_unspoken: bool


class PageReader(HTMLParser):
    """Collects the text of one page, one paragraph per block, without markup or notes.

    The HTML format uses it too, for a whole book in one page.
    """

    def __init__(self) -> None:
        super().__init__()
        self.paragraphs: list[str] = []
        self.first_heading = ""
        self.chapter_starts: list[int] = []
        """The index in `paragraphs` of each `h1` or `h2`, which starts a chapter in HTML."""
        self._open_tags: list[_OpenTag] = []
        self._paragraph: list[str] = []
        self._raised_text: list[str] | None = None
        self._heading: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._end_paragraph()
        if tag in _CHAPTER_HEADINGS:
            self.chapter_starts.append(len(self.paragraphs))
        if tag in _VOID_TAGS:
            return
        attributes = dict(attrs)
        types = set((attributes.get("epub:type") or "").split())
        types |= set((attributes.get("role") or "").split())
        is_unspoken = tag in _UNSPOKEN_TAGS or not types.isdisjoint(_UNSPOKEN_TYPES)
        self._open_tags.append(_OpenTag(tag, is_unspoken))
        if tag == "sup" and self._raised_text is None:
            self._raised_text = []
        if tag in _TITLE_HEADINGS and not self.first_heading and self._heading is None:
            self._heading = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._end_paragraph()

    def handle_endtag(self, tag: str) -> None:
        if tag not in {open_tag.name for open_tag in self._open_tags}:
            return
        # A page with a tag that was never closed still closes its inner tags here.
        while self._open_tags.pop().name != tag:
            pass
        if tag == "sup" and self._raised_text is not None:
            raised_text = "".join(self._raised_text)
            self._raised_text = None
            if not _FOOTNOTE_MARK.fullmatch(raised_text.strip()):
                self._add_text(raised_text)
        if tag in _TITLE_HEADINGS and self._heading is not None:
            self.first_heading = " ".join("".join(self._heading).split())
            self._heading = None
        if tag in _BLOCK_TAGS:
            self._end_paragraph()

    def handle_data(self, data: str) -> None:
        if any(open_tag.is_unspoken for open_tag in self._open_tags):
            return
        if self._raised_text is not None:
            self._raised_text.append(data)
        else:
            self._add_text(data)

    def close(self) -> None:
        super().close()
        self._end_paragraph()

    def _add_text(self, text: str) -> None:
        self._paragraph.append(text)
        if self._heading is not None:
            self._heading.append(text)

    def _end_paragraph(self) -> None:
        if self._paragraph:
            self.paragraphs.append("".join(self._paragraph))
            self._paragraph = []

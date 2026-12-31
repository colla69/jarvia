"""A book in one HTML page. Each `h1` and `h2` starts a chapter."""

from html.parser import HTMLParser
from pathlib import Path

from jarvia.books.book import BookDetails, Chapter, UnreadableBook, clean_paragraphs
from jarvia.books.formats.epub import PageReader

EXTENSIONS = (".html", ".htm", ".xhtml")


class HtmlFormat:
    extensions = EXTENSIONS
    preference = 4

    def read_details(self, path: Path) -> BookDetails:
        reader = _DetailsReader()
        reader.feed(_read_page(path))
        reader.close()
        title = " ".join("".join(reader.title).split())
        return BookDetails(title=title or path.stem, author=reader.author)

    def read_chapters(self, path: Path) -> list[Chapter]:
        reader = PageReader()
        reader.feed(_read_page(path))
        reader.close()
        starts = [0, *reader.chapter_starts, len(reader.paragraphs)]
        chapters = []
        for start, end in zip(starts, starts[1:], strict=False):
            paragraphs = clean_paragraphs(reader.paragraphs[start:end])
            if paragraphs:
                is_heading = start in reader.chapter_starts
                chapters.append(Chapter(paragraphs[0] if is_heading else "", paragraphs))
        return chapters


BOOK_FORMAT = HtmlFormat


def _read_page(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror}") from error


class _DetailsReader(HTMLParser):
    """Reads the `title` element and `<meta name="author">`."""

    def __init__(self) -> None:
        super().__init__()
        self.title: list[str] = []
        self.author = ""
        self._is_in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "title":
            self._is_in_title = True
        elif tag == "meta" and (attributes.get("name") or "").lower() in {"author", "dc.creator"}:
            self.author = " ".join((attributes.get("content") or "").split())

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._is_in_title = False

    def handle_data(self, data: str) -> None:
        if self._is_in_title:
            self.title.append(data)

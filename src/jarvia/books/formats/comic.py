"""A comic archive: pictures only. It is listed, so the owner knows of it, and never opened."""

from pathlib import Path

from jarvia.books.book import BookDetails, Chapter, UnreadableBook

EXTENSIONS = (".cbz", ".cbr")
COMIC_NOTE = "a comic, which I cannot read aloud"


class ComicFormat:
    extensions = EXTENSIONS
    # After every other format: a comic is never the best copy of a book.
    preference = 100

    def read_details(self, path: Path) -> BookDetails:
        return BookDetails(title=path.stem, author="", note=COMIC_NOTE)

    def read_chapters(self, path: Path) -> list[Chapter]:
        raise UnreadableBook(f"This is {COMIC_NOTE}.")


BOOK_FORMAT = ComicFormat

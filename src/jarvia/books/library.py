"""The owner's library: every book file under one folder, at any depth.

Reading the title and author of thousands of books takes a while, so the list is kept in an
index file with the size and the change time of each file. A scan reads only the files that are
new or changed since then.
"""

import importlib
import json
import logging
import os
import pkgutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from jarvia.books import formats as formats_package
from jarvia.books.book import Book, BookDetails, BookFormat
from jarvia.books.converted import CONVERTED_FOLDER_NAME, ConvertedFormat

logger = logging.getLogger(__name__)

INDEX_NAME = "library-index.json"

# A newer Jarvia that stores other things in the index raises this, and the index is rebuilt.
_INDEX_VERSION = 2


@dataclass(frozen=True)
class Library:
    books: tuple[Book, ...]
    """In the order of their paths. A book that exists in several formats is here once."""

    @classmethod
    def scan(
        cls, folder: Path, index_path: Path, formats: tuple[BookFormat, ...] | None = None
    ) -> "Library":
        """Find the books under `folder`, and keep the index at `index_path` up to date.

        Without `formats`, every known format is read, and converted books are kept next to
        the index.
        """
        if formats is None:
            formats = known_formats(index_path.parent / CONVERTED_FOLDER_NAME)
        formats_by_extension = _formats_by_extension(formats)
        old_entries = _read_index(index_path, folder)
        entries = {}
        for path in _book_files(folder, formats_by_extension):
            relative_path = path.relative_to(folder).as_posix()
            entry = _entry(path, old_entries.get(relative_path), formats_by_extension)
            if entry is not None:
                entries[relative_path] = entry
        if entries != old_entries:
            _write_index(index_path, folder, entries)
        books = [
            Book(
                path=folder / relative_path,
                title=entry["title"],
                author=entry["author"],
                book_format=_format_of(relative_path, formats_by_extension),
                note=entry["note"],
            )
            for relative_path, entry in sorted(entries.items())
            if entry["is_readable"]
        ]
        return cls(_best_copies(books))

    def find(self, words: str) -> list[Book]:
        """The books whose title and author hold all the words. A title that starts so is first."""
        query = _normalized(words)
        if not query:
            return []
        matches = [
            book
            for book in self.books
            if _has_all_word_beginnings(_normalized(f"{book.title} {book.author}"), query)
        ]
        return sorted(
            matches,
            key=lambda book: (not _normalized(book.title).startswith(query), _sort_key(book)),
        )

    def by_author(self, words: str) -> list[Book]:
        query = _normalized(words)
        matches = [book for book in self.books if _has_all_words(_normalized(book.author), query)]
        return sorted(matches, key=_sort_key)


def known_formats(converted_folder: Path) -> tuple[BookFormat, ...]:
    """Every format in `jarvia.books.formats`, and Calibre for the formats that are left."""
    return (*discovered_formats(formats_package), ConvertedFormat(converted_folder))


def discovered_formats(package: ModuleType) -> tuple[BookFormat, ...]:
    """The format of each module in `package`, so a new format is a new file and nothing else.

    Such a module has `EXTENSIONS` and `BOOK_FORMAT`, a class like `BookFormat`. A module
    whose name starts with "_" holds shared code and is no format.
    """
    found = []
    for module_info in sorted(pkgutil.iter_modules(package.__path__), key=lambda info: info.name):
        if module_info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{package.__name__}.{module_info.name}")
        found.append(module.BOOK_FORMAT())
    return tuple(found)


def details_of(path: Path, book_format: BookFormat) -> BookDetails:
    return book_format.read_details(path)


def _formats_by_extension(formats: tuple[BookFormat, ...]) -> dict[str, BookFormat]:
    return {
        extension: book_format for book_format in formats for extension in book_format.extensions
    }


def _format_of(name: str, formats_by_extension: dict[str, BookFormat]) -> BookFormat | None:
    """The format of the longest extension that ends the name, so ".fb2.zip" wins over ".zip"."""
    lower_name = name.lower()
    matches = [extension for extension in formats_by_extension if lower_name.endswith(extension)]
    return formats_by_extension[max(matches, key=len)] if matches else None


def _best_copies(books: list[Book]) -> tuple[Book, ...]:
    """Each book once: of the files with the same title and author, the best format.

    A file without an author, such as a converted book that is named after its file, counts as
    the same book as any file with its title. Two files in the same format stay, as they can be
    two books, such as "Notes" in two folders.
    """
    books_by_title: dict[str, list[Book]] = {}
    for book in books:
        books_by_title.setdefault(_normalized(book.title), []).append(book)
    return tuple(
        book
        for book in books
        if not any(
            _is_better_copy(other, book) for other in books_by_title[_normalized(book.title)]
        )
    )


def _is_better_copy(other: Book, book: Book) -> bool:
    """Whether the other file holds the same book in a format that is read more easily."""
    other_author = _normalized(other.author)
    author = _normalized(book.author)
    same_author = not other_author or not author or other_author == author
    return same_author and other.book_format.preference < book.book_format.preference


def _book_files(folder: Path, formats_by_extension: dict[str, BookFormat]) -> list[Path]:
    paths = []
    for parent, folder_names, file_names in os.walk(folder, onerror=_log_unreadable_folder):
        # Hidden files, such as the "._" copies that macOS leaves on a USB stick, are no books.
        folder_names[:] = [name for name in folder_names if not name.startswith(".")]
        paths.extend(
            Path(parent) / name
            for name in file_names
            if not name.startswith(".") and _format_of(name, formats_by_extension) is not None
        )
    return paths


def _log_unreadable_folder(error: OSError) -> None:
    logger.warning("Skipped the folder %s: %s", error.filename, error.strerror)


def _entry(
    path: Path, old_entry: dict | None, formats_by_extension: dict[str, BookFormat]
) -> dict | None:
    """The entry of the index for one file, read again only if the file changed."""
    try:
        status = path.stat()
    except OSError as error:
        logger.warning("Skipped the book %s: %s", path, error.strerror)
        return None
    is_unchanged = (
        old_entry is not None
        and old_entry["size"] == status.st_size
        and old_entry["modified"] == status.st_mtime_ns
    )
    if is_unchanged:
        return old_entry
    entry = {"size": status.st_size, "modified": status.st_mtime_ns}
    try:
        details = details_of(path, _format_of(path.name, formats_by_extension))
    # A broken file can raise nearly any error, and one such file must not empty the library.
    except Exception as error:
        # Kept in the index, so the next scan does not try the same broken file again.
        logger.warning("Skipped the book %s: %s", path, error)
        return {**entry, "is_readable": False, "title": "", "author": "", "note": ""}
    return {
        **entry,
        "is_readable": True,
        "title": details.title,
        "author": details.author,
        "note": details.note,
    }


def _read_index(index_path: Path, folder: Path) -> dict[str, dict]:
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
        if index["version"] != _INDEX_VERSION or index["folder"] != str(folder):
            return {}
        return {entry["path"]: _checked_entry(entry) for entry in index["books"]}
    except (OSError, ValueError, KeyError, TypeError):
        # Without a usable index, the scan reads every book once more.
        return {}


def _checked_entry(entry: dict) -> dict:
    checked = {
        "size": entry["size"],
        "modified": entry["modified"],
        "is_readable": entry["is_readable"],
        "title": entry["title"],
        "author": entry["author"],
        "note": entry["note"],
    }
    if not all(isinstance(checked[key], str) for key in ("title", "author", "note")):
        raise TypeError("the title, the author and the note of a book are texts")
    return checked


def _write_index(index_path: Path, folder: Path, entries: dict[str, dict]) -> None:
    index = {
        "version": _INDEX_VERSION,
        "folder": str(folder),
        "books": [{"path": path, **entry} for path, entry in sorted(entries.items())],
    }
    unfinished_path = index_path.with_name(index_path.name + ".new")
    try:
        index_path.parent.mkdir(parents=True, exist_ok=True)
        unfinished_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
        # The rename replaces the old index at once, so a crash never leaves half an index.
        os.replace(unfinished_path, index_path)
    except OSError as error:
        logger.warning("Could not keep the library index %s: %s", index_path, error.strerror)


def _normalized(text: str) -> str:
    """Lower case without accents, with every mark between words made a space."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    letters = "".join(char if char.isalnum() else " " for char in without_accents.casefold())
    return " ".join(letters.split())


def _has_all_word_beginnings(text: str, query: str) -> bool:
    """Each word of the query begins a word of the text: "night" finds "Nightfall"."""
    text_words = text.split()
    return all(any(word.startswith(part) for word in text_words) for part in query.split())


def _has_all_words(text: str, query: str) -> bool:
    """Each word of the query is a whole word of the text: "Ada" does not find "Adams"."""
    text_words = set(text.split())
    return all(part in text_words for part in query.split())


def _sort_key(book: Book) -> str:
    return _normalized(book.title)

"""`jarvia book`: lists and finds the books of the owner's library, and names their chapters.

Every action only reads. The lines are for the helper, which answers the owner in its own words.
"""

import argparse
import sys

from jarvia.books.book import Book, UnreadableBook
from jarvia.books.library import INDEX_NAME, Library
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._start import load_settings
from jarvia.config import ConfigError, default_config_path
from jarvia.helper import HelperError, helper_folder
from jarvia.settings.library import LibraryConfig

EXIT_BOOK_ERROR = 1

LONGEST_LIST = 30
MOST_MATCHES = 10


class _NoLibrary(Exception):
    """The library cannot be used. The message says what the owner can do."""


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("book", help="list and find the books of your library")
    # No --config, as for `jarvia session`: the index belongs to the helper folder.
    actions = parser.add_subparsers(dest="action", title="actions")
    listing = actions.add_parser("list", help=f"name up to {LONGEST_LIST} books and count them")
    listing.add_argument("--author", nargs="+", metavar="WORD", help="only books by this author")
    finding = actions.add_parser("find", help=f"name up to {MOST_MATCHES} books that match")
    finding.add_argument("words", nargs="+", help="words of the title or the author")
    chapters = actions.add_parser("chapters", help="name the chapters of the book that matches")
    chapters.add_argument("words", nargs="+", help="words of the title or the author")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one book action and print the lines for the helper."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    try:
        library = _scanned_library()
        if arguments.action == "list":
            lines = _list_lines(library, arguments.author)
        elif arguments.action == "find":
            lines = _find_lines(library, " ".join(arguments.words))
        else:
            lines = _chapter_lines(library, " ".join(arguments.words))
    except (_NoLibrary, ConfigError, HelperError, UnreadableBook) as error:
        print(error, file=sys.stderr)
        return EXIT_BOOK_ERROR
    print("\n".join(lines))
    return EXIT_OK


def _scanned_library() -> Library:
    folder = load_settings().section(LibraryConfig).folder
    if folder is None:
        raise _NoLibrary(
            f"No library folder is set. Set library.folder in {default_config_path()}."
        )
    if not folder.is_dir():
        raise _NoLibrary(f"The library folder {folder} does not exist.")
    return Library.scan(folder, helper_folder() / INDEX_NAME)


def _list_lines(library: Library, author_words: list[str] | None) -> list[str]:
    if author_words:
        author = " ".join(author_words)
        books = library.by_author(author)
        if not books:
            return [f"No book by {author}."]
    else:
        books = list(library.books)
        if not books:
            return ["The library holds no books."]
    lines = [_book_line(book) for book in books[:LONGEST_LIST]]
    if len(books) > LONGEST_LIST:
        lines.append(f"{LONGEST_LIST} of {_count(len(books))} shown.")
    else:
        lines.append(f"{_count(len(books))}.")
    return lines


def _find_lines(library: Library, words: str) -> list[str]:
    books = library.find(words)
    if not books:
        return [f"No book matches {words}."]
    lines = [_book_line(book) for book in books[:MOST_MATCHES]]
    if len(books) > MOST_MATCHES:
        lines.append(f"{MOST_MATCHES} of {_count(len(books))} shown.")
    return lines


def _chapter_lines(library: Library, words: str) -> list[str]:
    books = library.find(words)
    if not books:
        return [f"No book matches {words}."]
    book = books[0]
    chapters = book.chapters()
    lines = [f"{_book_line(book)}: {len(chapters)} chapters."]
    lines.extend(
        f"{number}. {chapter.title or '(no title)'}"
        for number, chapter in enumerate(chapters, start=1)
    )
    return lines


def _book_line(book: Book) -> str:
    line = f"{book.title} by {book.author}" if book.author else book.title
    return f"{line}, {book.note}" if book.note else line


def _count(number: int) -> str:
    return "1 book" if number == 1 else f"{number} books"

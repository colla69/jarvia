import json
import logging
import os
import zipfile

import pytest

from jarvia.books import library as library_module
from jarvia.books.book import Book, UnreadableBook
from jarvia.books.formats.plain_text import PlainTextFormat
from jarvia.books.library import Library, discovered_formats, known_formats

from .conftest import Page


@pytest.fixture
def folder(tmp_path):
    books = tmp_path / "Books"
    (books / "deep" / "deeper").mkdir(parents=True)
    return books


@pytest.fixture
def index_path(tmp_path):
    return tmp_path / "helper" / "library-index.json"


def write_epub(made_up_epub, path, title, author):
    made_up_epub(title=title, author=author, pages=[Page("a.xhtml", "<p>Text.</p>")]).write(path)


def test_the_library_is_every_book_file_at_any_depth(folder, index_path, made_up_epub):
    write_epub(made_up_epub, folder / "deep" / "deeper" / "voyage.EPUB", "Voyage", "Ada Example")
    (folder / "Notes On Things.txt").write_text("Some notes.")
    (folder / "cover.jpg").write_bytes(b"\xff\xd8")
    (folder / "data.xyz").write_bytes(b"?")
    (folder / "deep" / "Old Scan.djvu").write_bytes(b"made up")

    books = Library.scan(folder, index_path).books

    assert sorted(book.title for book in books) == ["Notes On Things", "Old Scan", "Voyage"]


def test_every_format_of_the_issue_is_known(tmp_path):
    extensions = {
        extension for book_format in known_formats(tmp_path) for extension in book_format.extensions
    }

    assert extensions == {
        ".epub", ".txt", ".text", ".md", ".pdf", ".mobi", ".azw", ".azw3", ".prc", ".fb2",
        ".fb2.zip", ".html", ".htm", ".xhtml", ".docx", ".odt", ".rtf", ".cbz", ".cbr",
        ".djvu", ".lit", ".lrf", ".pdb", ".chm", ".kfx", ".doc", ".snb", ".tcr",
    }  # fmt: skip


def test_a_format_module_is_found_without_being_listed(tmp_path, monkeypatch):
    package = tmp_path / "made_up_formats"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "_shared.py").write_text("raise AssertionError('a shared module is no format')")
    (package / "scroll.py").write_text(
        "EXTENSIONS = ('.scroll',)\n"
        "class ScrollFormat:\n"
        "    extensions = EXTENSIONS\n"
        "    preference = 50\n"
        "BOOK_FORMAT = ScrollFormat\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    import made_up_formats

    (found,) = discovered_formats(made_up_formats)

    assert found.extensions == (".scroll",)


def test_a_book_in_several_formats_is_listed_once_and_opens_the_best(
    folder, index_path, made_up_epub
):
    write_epub(made_up_epub, folder / "voyage.epub", "Voyage", "Ada Example")
    (folder / "deep" / "Voyage.txt").write_text("Author: Ada Example\n\nText.")
    (folder / "Voyage.md").write_text("Author: Ada Example\n\nText.")
    (folder / "Voyage.doc").write_bytes(b"named after its file, without an author")
    (folder / "Voyage.txt").write_text("Author: Someone Else\n\nAnother book.")
    (folder / "Notes.txt").write_text("Mine.")
    (folder / "deep" / "Notes.txt").write_text("Also mine.")
    (folder / "Notes.cbz").write_bytes(b"a comic of the same name")

    books = Library.scan(folder, index_path).books

    assert sorted((book.title, book.path.name) for book in books) == [
        ("Notes", "Notes.txt"),
        ("Notes", "Notes.txt"),
        ("Voyage", "Voyage.txt"),
        ("Voyage", "voyage.epub"),
    ]


def test_a_comic_is_listed_with_its_note(folder, index_path):
    (folder / "Made-Up Heroes.cbz").write_bytes(b"never opened")

    (book,) = Library.scan(folder, index_path).books

    assert book.note == "a comic, which I cannot read aloud"


def test_a_zipped_fiction_book_is_found_by_its_double_extension(folder, index_path):
    (folder / "archive.zip").write_bytes(b"no book")
    fiction_book = (
        '<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0"><description>'
        "<title-info><book-title>Zipped Tale</book-title></title-info></description>"
        "<body><section><p>Text.</p></section></body></FictionBook>"
    )
    with zipfile.ZipFile(folder / "tale.fb2.zip", "w") as archive:
        archive.writestr("tale.fb2", fiction_book)

    (book,) = Library.scan(folder, index_path).books

    assert book.title == "Zipped Tale"
    assert book.chapters()[0].sentences() == ["Text."]


def test_a_book_opens_only_when_its_chapters_are_needed(folder, index_path):
    (folder / "tale.txt").write_text("Chapter 1\n\nOnce.\n")
    (book,) = Library.scan(folder, index_path).books
    (folder / "tale.txt").write_text("Chapter 1\n\nTwice.\n")

    assert book.chapters()[0].sentences() == ["Twice."]


def test_an_unreadable_file_is_named_in_the_log_and_skipped(folder, index_path, caplog):
    (folder / "broken.epub").write_text("not a zip")
    (folder / "fine.txt").write_text("Fine.")

    with caplog.at_level(logging.WARNING):
        books = Library.scan(folder, index_path).books

    assert [book.title for book in books] == ["fine"]
    assert "broken.epub" in caplog.text


class BreakingFormat:
    """A reader that fails in a way that it does not expect."""

    extensions = (".odd",)
    preference = 1

    def read_details(self, path):
        raise RecursionError("nested too deep")

    def read_chapters(self, path):
        raise RecursionError("nested too deep")


def test_a_file_that_breaks_its_reader_does_not_stop_the_scan(folder, index_path, caplog):
    (folder / "broken.odd").write_text("x")
    (folder / "fine.txt").write_text("Fine.")

    with caplog.at_level(logging.WARNING):
        books = Library.scan(folder, index_path, (BreakingFormat(), PlainTextFormat())).books

    assert [book.title for book in books] == ["fine"]
    assert "broken.odd" in caplog.text


@pytest.mark.parametrize("encoding", ["gb2312", "made-up-encoding"])
def test_a_fiction_book_in_an_odd_encoding_is_skipped(folder, index_path, caplog, encoding):
    (folder / "odd.fb2").write_text(f'<?xml version="1.0" encoding="{encoding}"?><FictionBook/>')
    (folder / "fine.txt").write_text("Fine.")

    with caplog.at_level(logging.WARNING):
        books = Library.scan(folder, index_path).books

    assert [book.title for book in books] == ["fine"]
    assert "odd.fb2" in caplog.text


def test_an_unexpected_error_while_a_book_opens_makes_it_unreadable(tmp_path):
    book = Book(tmp_path / "broken.odd", "Broken", "", BreakingFormat())

    with pytest.raises(UnreadableBook, match="nested too deep"):
        book.chapters()


def test_the_index_is_kept_and_only_changed_files_are_read_again(
    folder, index_path, made_up_epub, monkeypatch
):
    write_epub(made_up_epub, folder / "one.epub", "First Title", "Ada Example")
    write_epub(made_up_epub, folder / "two.epub", "Second Title", "Bea Sample")
    Library.scan(folder, index_path)
    index = json.loads(index_path.read_text())
    assert sorted(entry["title"] for entry in index["books"]) == ["First Title", "Second Title"]

    write_epub(made_up_epub, folder / "two.epub", "Changed Title", "Bea Sample")
    # Make sure the change time differs, even on a file system with a coarse clock.
    os.utime(folder / "two.epub", ns=(1, 1))
    (folder / "one.epub").rename(folder / "deep" / "one.epub")
    read_paths = []
    real_details = library_module.details_of

    def counting_details(path, book_format):
        read_paths.append(path.name)
        return real_details(path, book_format)

    monkeypatch.setattr(library_module, "details_of", counting_details)
    books = Library.scan(folder, index_path).books

    assert sorted(book.title for book in books) == ["Changed Title", "First Title"]
    assert sorted(read_paths) == ["one.epub", "two.epub"]

    read_paths.clear()
    Library.scan(folder, index_path)
    assert read_paths == []


def test_a_broken_index_is_built_again(folder, index_path):
    (folder / "tale.txt").write_text("x")
    index_path.parent.mkdir()
    index_path.write_text("{not json")

    assert [book.title for book in Library.scan(folder, index_path).books] == ["tale"]


@pytest.fixture
def shelf(folder, index_path, made_up_epub):
    for name, title, author in [
        ("a.epub", "Night Sea", "Zoë Écrivain"),
        ("b.epub", "The Deep Night", "Ada Example"),
        ("c.epub", "Morning", "Ada Example"),
        ("d.epub", "Nightfall", "Bea Sample"),
        ("e.epub", "Knightly Tales", "Joanne Adams"),
    ]:
        write_epub(made_up_epub, folder / name, title, author)
    return Library.scan(folder, index_path)


def test_find_ignores_case_and_accents_and_ranks_titles_that_start_with_the_words_first(shelf):
    assert [book.title for book in shelf.find("NIGHT")] == [
        "Night Sea",
        "Nightfall",
        "The Deep Night",
    ]
    assert [book.title for book in shelf.find("zoe ecrivain")] == ["Night Sea"]
    assert [book.title for book in shelf.find("example morning")] == ["Morning"]
    assert shelf.find("nothing like this") == []
    assert shelf.find("ann") == []


def test_books_by_an_author_match_whole_words(shelf):
    assert [book.title for book in shelf.by_author("ada")] == ["Morning", "The Deep Night"]
    assert [book.title for book in shelf.by_author("adams")] == ["Knightly Tales"]

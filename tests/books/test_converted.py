import subprocess
import sys

import pytest

from jarvia.books.book import PROTECTED_BOOK, SCANNED_BOOK, UnreadableBook
from jarvia.books.converted import NEEDS_CALIBRE, ConvertedFormat, run_command_with_timeout

from .conftest import Page


class FakeEbookConvert:
    """Stands in for Calibre's `ebook-convert`: it writes a made-up EPUB where it is told."""

    def __init__(self, made_up_epub, text="<p>The old tale was told.</p>", returncode=0, output=""):
        self.calls = []
        self._epub = made_up_epub(pages=[Page("a.xhtml", text, toc_title="Tale")])
        self._returncode = returncode
        self._output = output

    def __call__(self, command):
        self.calls.append(command)
        if self._returncode == 0:
            self._epub.write(command[2])
        return subprocess.CompletedProcess(command, self._returncode, self._output, "")


def converted_format(folder, converter):
    return ConvertedFormat(
        folder, find_converter=lambda: "/made/up/ebook-convert", run_command=converter
    )


def test_a_book_is_converted_once_and_read_as_epub(tmp_path, made_up_epub):
    book = tmp_path / "Old Tale.lit"
    book.write_bytes(b"made up")
    converter = FakeEbookConvert(made_up_epub)
    book_format = converted_format(tmp_path / "converted-books", converter)

    (chapter,) = book_format.read_chapters(book)
    book_format.read_chapters(book)

    assert (chapter.title, chapter.sentences()) == ("Tale", ["The old tale was told."])
    assert len(converter.calls) == 1
    command = converter.calls[0]
    assert command[:2] == ["/made/up/ebook-convert", str(book)]
    assert command[2].endswith(".epub")
    assert [path.suffix for path in (tmp_path / "converted-books").iterdir()] == [".epub"]
    assert book_format.read_details(book).title == "Old Tale"


def test_without_calibre_jarvia_says_it_needs_it(tmp_path):
    book = tmp_path / "old.chm"
    book.write_bytes(b"made up")
    book_format = ConvertedFormat(tmp_path / "converted-books", find_converter=lambda: None)

    with pytest.raises(UnreadableBook, match=NEEDS_CALIBRE):
        book_format.read_chapters(book)


def test_a_failed_conversion_leaves_no_copy(tmp_path, made_up_epub):
    book = tmp_path / "old.lrf"
    book.write_bytes(b"made up")
    converter = FakeEbookConvert(made_up_epub, returncode=1, output="Some error")

    with pytest.raises(UnreadableBook, match="Calibre could not convert this book."):
        converted_format(tmp_path / "converted-books", converter).read_chapters(book)
    assert list((tmp_path / "converted-books").iterdir()) == []


def test_a_book_that_calibre_finds_copy_protected(tmp_path, made_up_epub):
    book = tmp_path / "bought.kfx"
    book.write_bytes(b"made up")
    converter = FakeEbookConvert(made_up_epub, returncode=1, output="DRMError: This book is locked")

    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        converted_format(tmp_path / "converted-books", converter).read_chapters(book)


def test_a_djvu_without_text_is_a_scan(tmp_path, made_up_epub):
    book = tmp_path / "scan.djvu"
    book.write_bytes(b"made up")
    converter = FakeEbookConvert(made_up_epub, text="<p>12</p><p>Page.</p>")

    with pytest.raises(UnreadableBook, match=SCANNED_BOOK):
        converted_format(tmp_path / "converted-books", converter).read_chapters(book)


def test_the_command_is_run_as_a_list_and_its_output_kept():
    result = run_command_with_timeout([sys.executable, "-c", "print('ok')"])

    assert result.stdout.strip() == "ok"


def test_a_missing_command_is_unreadable_not_a_crash(tmp_path):
    with pytest.raises(UnreadableBook, match="Calibre could not be started"):
        run_command_with_timeout([str(tmp_path / "no-such-command")])

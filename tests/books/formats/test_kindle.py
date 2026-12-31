import struct

import pytest

from jarvia.books.book import PROTECTED_BOOK, UnreadableBook
from jarvia.books.formats.kindle import KindleFormat

from ..conftest import Page

_RECORD_START = 78 + 8 + 2
_MOBI_HEADER_LENGTH = 232


def write_mobi(path, title="The Made-Up River", author="Bea Sample", encryption=0):
    """The header of a Kindle book, enough for its details. The text is never in it."""
    exth_records = b"".join(
        struct.pack(">LL", record_type, 8 + len(data)) + data
        for record_type, data in [(100, author.encode()), (503, title.encode())]
    )
    exth = b"EXTH" + struct.pack(">LL", 12 + len(exth_records), 2) + exth_records
    full_name = b"Short Name"
    name_offset = 16 + _MOBI_HEADER_LENGTH + len(exth)
    palm_doc = struct.pack(">HHLHHHH", 2, 0, 1000, 1, 4096, encryption, 0)
    mobi = bytearray(_MOBI_HEADER_LENGTH)
    mobi[0:4] = b"MOBI"
    struct.pack_into(">LLL", mobi, 4, _MOBI_HEADER_LENGTH, 2, 65001)
    struct.pack_into(">LL", mobi, 84 - 16, name_offset, len(full_name))
    struct.pack_into(">L", mobi, 128 - 16, 0x40)
    record = palm_doc + bytes(mobi) + exth + full_name
    database_name = b"Made_Up_River".ljust(32, b"\0")
    header = database_name + bytes(28) + b"BOOKMOBI" + bytes(8) + struct.pack(">H", 1)
    header += struct.pack(">LL", _RECORD_START, 0) + bytes(2)
    path.write_bytes(header + record)
    return path


def test_reads_title_and_author_from_the_header(tmp_path):
    path = write_mobi(tmp_path / "B00MADEUP.azw3")

    details = KindleFormat().read_details(path)

    assert (details.title, details.author) == ("The Made-Up River", "Bea Sample")


def test_the_unpacked_book_is_read_by_its_own_reader(tmp_path, made_up_epub):
    path = write_mobi(tmp_path / "river.mobi")
    unpack_folder = tmp_path / "unpacked"
    unpack_folder.mkdir()
    epub = made_up_epub(pages=[Page("a.xhtml", "<p>The river ran.</p>", toc_title="Flow")])
    epub.write(unpack_folder / "river.epub")
    unpacked = []

    def fake_unpack(book_path):
        unpacked.append(book_path)
        return unpack_folder, unpack_folder / "river.epub"

    (chapter,) = KindleFormat(unpack=fake_unpack).read_chapters(path)

    assert (chapter.title, chapter.sentences()) == ("Flow", ["The river ran."])
    assert unpacked == [path]
    assert not unpack_folder.exists()


def test_an_old_kindle_book_unpacks_to_html(tmp_path):
    path = write_mobi(tmp_path / "river.prc")
    unpack_folder = tmp_path / "unpacked"
    unpack_folder.mkdir()
    (unpack_folder / "book.html").write_text("<h1>Source</h1><p>Water.</p>")

    def fake_unpack(book_path):
        return unpack_folder, unpack_folder / "book.html"

    (chapter,) = KindleFormat(unpack=fake_unpack).read_chapters(path)

    assert chapter.title == "Source"


def test_a_copy_protected_book_is_never_unpacked(tmp_path):
    path = write_mobi(tmp_path / "locked.azw", encryption=2)

    def unpack_that_must_not_run(book_path):
        raise AssertionError("a protected book was unpacked")

    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        KindleFormat(unpack=unpack_that_must_not_run).read_chapters(path)


def test_a_kfx_book_is_copy_protected(tmp_path):
    path = tmp_path / "new.azw"
    path.write_bytes(b"\xeaDRMION\xee" + bytes(100))

    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        KindleFormat().read_chapters(path)


def test_a_file_that_is_no_kindle_book_is_unreadable(tmp_path):
    path = tmp_path / "fake.mobi"
    path.write_bytes(b"not a book at all")

    with pytest.raises(UnreadableBook):
        KindleFormat().read_details(path)

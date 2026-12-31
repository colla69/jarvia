"""A Kindle book: MOBI, AZW, AZW3 or PRC.

The title, the author and the copy protection are read from the header of the file, which is
fast. Only reading the chapters unpacks the book with the `mobi` package, into an EPUB, an
HTML page or a PDF, which the reader of that format then reads.
"""

import shutil
import struct
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from jarvia.books.book import (
    PROTECTED_BOOK,
    BookDetails,
    BookFormat,
    Chapter,
    RefusedBook,
    UnreadableBook,
)
from jarvia.books.formats.epub import EpubFormat
from jarvia.books.formats.html import HtmlFormat
from jarvia.books.formats.pdf import PdfFormat

EXTENSIONS = (".mobi", ".azw", ".azw3", ".prc")

Unpacker = Callable[[Path], tuple[Path, Path]]
"""Unpacks a Kindle book into a new folder. Gives the folder and the unpacked book in it."""

_BOOK_TYPES = frozenset({b"BOOKMOBI", b"TEXtREAd"})
# A KFX book, which Amazon sells with a ".azw" name too, is always copy protected.
_KFX_START = b"\xeaDRMION\xee"
# The header and its records sit in the first record of the file, well inside this.
_HEADER_BYTES = 1024 * 1024
_NOT_ENCRYPTED = 0
_UTF8 = 65001
_EXTH_AUTHOR = 100
_EXTH_TITLE = 503
_EXTH_FLAG = 0x40


class KindleFormat:
    extensions = EXTENSIONS
    preference = 2

    def __init__(self, unpack: Unpacker | None = None) -> None:
        self._unpack = unpack or _unpack_with_mobi

    def read_details(self, path: Path) -> BookDetails:
        header = _Header.read(path)
        return BookDetails(title=header.title or path.stem, author=header.author)

    def read_chapters(self, path: Path) -> list[Chapter]:
        if _Header.read(path).is_copy_protected:
            raise RefusedBook(PROTECTED_BOOK)
        folder, unpacked_book = self._unpack(path)
        try:
            return _reader_for(unpacked_book).read_chapters(unpacked_book)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


BOOK_FORMAT = KindleFormat


def _reader_for(unpacked_book: Path) -> BookFormat:
    readers: list[BookFormat] = [EpubFormat(), HtmlFormat(), PdfFormat()]
    for reader in readers:
        if unpacked_book.suffix.lower() in reader.extensions:
            return reader
    raise UnreadableBook(f"not a readable Kindle book: it unpacks to {unpacked_book.name}")


def _unpack_with_mobi(path: Path) -> tuple[Path, Path]:
    import mobi

    try:
        folder, unpacked_book = mobi.extract(str(path))
    # The package raises many kinds of errors for a book that it cannot unpack.
    except Exception as error:
        raise UnreadableBook(f"not a readable Kindle book: {error}") from error
    return Path(folder), Path(unpacked_book)


@dataclass(frozen=True)
class _Header:
    title: str
    author: str
    is_copy_protected: bool

    @classmethod
    def read(cls, path: Path) -> "_Header":
        try:
            with path.open("rb") as file:
                content = file.read(_HEADER_BYTES)
        except OSError as error:
            raise UnreadableBook(f"the file cannot be read: {error.strerror}") from error
        if content.startswith(_KFX_START):
            return cls(title="", author="", is_copy_protected=True)
        try:
            return cls._from_palm_database(content)
        except (struct.error, IndexError) as error:
            raise UnreadableBook("not a readable Kindle book: the header is cut short") from error

    @classmethod
    def _from_palm_database(cls, content: bytes) -> "_Header":
        if content[60:68] not in _BOOK_TYPES:
            raise UnreadableBook("not a readable Kindle book")
        database_name = content[:32].split(b"\0")[0].decode("latin-1")
        (first_record,) = struct.unpack_from(">L", content, 78)
        (encryption,) = struct.unpack_from(">H", content, first_record + 12)
        is_copy_protected = encryption != _NOT_ENCRYPTED
        if content[first_record + 16 : first_record + 20] != b"MOBI":
            # An old PalmDOC book has no title or author besides the database name.
            return cls(database_name.replace("_", " "), "", is_copy_protected)
        mobi_header_length, _, encoding_number = struct.unpack_from(
            ">LLL", content, first_record + 20
        )
        encoding = "utf-8" if encoding_number == _UTF8 else "cp1252"
        name_offset, name_length = struct.unpack_from(">LL", content, first_record + 84)
        title = content[first_record + name_offset : first_record + name_offset + name_length]
        exth = {}
        (exth_flags,) = struct.unpack_from(">L", content, first_record + 128)
        if exth_flags & _EXTH_FLAG:
            exth = _exth_records(content, first_record + 16 + mobi_header_length)
        return cls(
            title=(exth.get(_EXTH_TITLE) or title).decode(encoding, errors="replace").strip(),
            author=exth.get(_EXTH_AUTHOR, b"").decode(encoding, errors="replace").strip(),
            is_copy_protected=is_copy_protected,
        )


def _exth_records(content: bytes, start: int) -> dict[int, bytes]:
    if content[start : start + 4] != b"EXTH":
        return {}
    (count,) = struct.unpack_from(">L", content, start + 8)
    records = {}
    position = start + 12
    for _ in range(count):
        record_type, length = struct.unpack_from(">LL", content, position)
        # The first record of a type counts, as there can be several authors.
        records.setdefault(record_type, content[position + 8 : position + length])
        position += length
    return records

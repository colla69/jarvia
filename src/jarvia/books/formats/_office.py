"""What Word and OpenDocument files share: a zip file of XML parts.

FictionBook, which is XML too, uses `text_of`.

The name starts with "_", so the library does not take this module for a format.
"""

import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree

from jarvia.books.book import UnreadableBook

# A Word or OpenDocument file with a password is no zip file but an OLE file, which starts so.
_OLE_FILE_START = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def is_password_file(path: Path) -> bool:
    try:
        with path.open("rb") as file:
            return file.read(len(_OLE_FILE_START)) == _OLE_FILE_START
    except OSError:
        return False


@contextmanager
def open_office_file(path: Path) -> Iterator[zipfile.ZipFile]:
    """Open the zip file, and turn every way in which it can be broken into `UnreadableBook`."""
    try:
        with zipfile.ZipFile(path) as archive:
            yield archive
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
        raise UnreadableBook(f"not a readable document: {error}") from error
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror or error}") from error


def read_xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element | None:
    if name not in archive.namelist():
        return None
    return ElementTree.fromstring(archive.read(name))


def text_of(element: ElementTree.Element | None) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())

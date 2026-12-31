"""The books in a format that Jarvia cannot read itself, read through Calibre.

Calibre's `ebook-convert` command turns such a book into an EPUB once. The EPUB is kept in a
folder of the helper, and the EPUB reader reads it. Without Calibre, the book is still listed,
and opening it says that Calibre is needed.
"""

import hashlib
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from jarvia.books.book import (
    PROTECTED_BOOK,
    SCAN_CHARACTERS,
    SCANNED_BOOK,
    BookDetails,
    Chapter,
    RefusedBook,
    UnreadableBook,
)
from jarvia.books.formats.epub import EpubFormat

EXTENSIONS = (".djvu", ".lit", ".lrf", ".pdb", ".chm", ".kfx", ".doc", ".snb", ".tcr")
CONVERTED_FOLDER_NAME = "converted-books"
NEEDS_CALIBRE = "I need Calibre to read this format. Install it, and I can."
CONVERSION_TIMEOUT_SECONDS = 5 * 60

_CONVERTER_NAME = "ebook-convert"
# On macOS, Calibre is an app, and its commands are not on the search path.
_MACOS_CONVERTER = Path("/Applications/calibre.app/Contents/MacOS/ebook-convert")
_SCANNED_FORMATS = frozenset({".djvu"})
# Calibre stops with "The DJVU file contains no text, only images, probably page scans."
_CALIBRE_FOUND_NO_TEXT = "contains no text"

ConverterFinder = Callable[[], str | None]
CommandRunner = Callable[[list[str]], subprocess.CompletedProcess]


class ConvertedFormat:
    extensions = EXTENSIONS
    preference = 10

    def __init__(
        self,
        converted_folder: Path,
        find_converter: ConverterFinder | None = None,
        run_command: CommandRunner | None = None,
    ) -> None:
        self._converted_folder = converted_folder
        self._find_converter = find_converter or find_ebook_convert
        self._run_command = run_command or run_command_with_timeout

    def read_details(self, path: Path) -> BookDetails:
        # Converting every such book for its title would take minutes each, so the name is used.
        return BookDetails(title=path.stem, author="")

    def read_chapters(self, path: Path) -> list[Chapter]:
        converter = self._find_converter()
        if converter is None:
            raise RefusedBook(NEEDS_CALIBRE)
        chapters = EpubFormat().read_chapters(self._converted_copy(path, converter))
        if path.suffix.lower() in _SCANNED_FORMATS and _character_count(chapters) < SCAN_CHARACTERS:
            raise RefusedBook(SCANNED_BOOK)
        return chapters

    def _converted_copy(self, path: Path, converter: str) -> Path:
        copy = self._converted_folder / _copy_name(path)
        if copy.is_file():
            return copy
        self._converted_folder.mkdir(parents=True, exist_ok=True)
        # Calibre picks the output format from the name, so the unfinished copy ends in ".epub".
        unfinished_copy = copy.with_name(f"unfinished-{copy.name}")
        try:
            result = self._run_command([converter, str(path), str(unfinished_copy)])
            if result.returncode != 0 or not unfinished_copy.is_file():
                raise RefusedBook(_failure_message(path, result))
            os.replace(unfinished_copy, copy)
        finally:
            # Left behind by a failure or a timeout. After a success, the file has moved.
            unfinished_copy.unlink(missing_ok=True)
        return copy


def find_ebook_convert() -> str | None:
    found = shutil.which(_CONVERTER_NAME)
    if found:
        return found
    return str(_MACOS_CONVERTER) if _MACOS_CONVERTER.is_file() else None


def run_command_with_timeout(command: list[str]) -> subprocess.CompletedProcess:
    """Run a command without a shell, and stop it after five minutes."""
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=CONVERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RefusedBook("Calibre took too long to convert this book.") from error
    except OSError as error:
        raise UnreadableBook(f"Calibre could not be started: {error.strerror}") from error


def _failure_message(path: Path, result: subprocess.CompletedProcess) -> str:
    """The sentence for the owner about a conversion that failed."""
    output = f"{result.stdout or ''}{result.stderr or ''}"
    if "DRM" in output:
        return PROTECTED_BOOK
    if path.suffix.lower() in _SCANNED_FORMATS and _CALIBRE_FOUND_NO_TEXT in output:
        return SCANNED_BOOK
    return "Calibre could not convert this book."


def _copy_name(path: Path) -> str:
    """A name that changes when the book changes, so that a changed book is converted again."""
    try:
        status = path.stat()
    except OSError as error:
        raise UnreadableBook(f"the file cannot be read: {error.strerror}") from error
    key = f"{path.resolve()}|{status.st_size}|{status.st_mtime_ns}"
    return f"{hashlib.sha256(key.encode()).hexdigest()[:16]}.epub"


def _character_count(chapters: list[Chapter]) -> int:
    paragraphs = [paragraph for chapter in chapters for paragraph in chapter.paragraphs]
    return sum(len("".join(paragraph.split())) for paragraph in paragraphs)

"""Adds the reader of books to the conversation of `jarvia chat` and `jarvia run`."""

import contextlib
import logging
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from jarvia.books.bookmarks import BOOKMARKS_NAME, Bookmarks
from jarvia.books.commands import ReaderReflex
from jarvia.books.library import INDEX_NAME, Library
from jarvia.books.reader import InterruptingBrain, InterruptingSpeaker, Reader
from jarvia.ports import Brain, Speaker
from jarvia.reflexes import Reflex

# With an index, a scan is done long before the owner can ask for a book.
LONGEST_WAIT_FOR_LIBRARY_SECONDS = 1

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reading:
    """What the conversation uses, so that the reading makes room for it."""

    reflexes: tuple[Reflex, ...]
    speaker: Speaker
    interrupting: Callable[[Brain], Brain]


@contextlib.contextmanager
def reading_books(
    library_folder: Path | None, helper_folder: Path, speaker: Speaker, speaking: threading.Lock
) -> Iterator[Reading]:
    """Read books during the `with` block. Without a library, change nothing."""
    if library_folder is None:
        yield Reading((), speaker, lambda brain: brain)
        return
    scan = _BackgroundScan(library_folder, helper_folder / INDEX_NAME)
    reader = Reader(speaker, speaking, Bookmarks(helper_folder / BOOKMARKS_NAME))
    reader.start()
    try:
        yield Reading(
            (ReaderReflex(reader, scan.library, speaker, speaking),),
            InterruptingSpeaker(speaker, reader),
            lambda brain: InterruptingBrain(brain, reader),
        )
    finally:
        reader.close()


class _BackgroundScan:
    """Looks through the folder in a thread, because the first scan of many books takes long."""

    def __init__(self, folder: Path, index_path: Path) -> None:
        self._folder = folder
        self._index_path = index_path
        self._library: Library | None = None
        self._thread = threading.Thread(target=self._scan, name="library-scan", daemon=True)
        self._thread.start()

    def library(self) -> Library | None:
        self._thread.join(LONGEST_WAIT_FOR_LIBRARY_SECONDS)
        return self._library

    def _scan(self) -> None:
        library = Library(())
        try:
            # A missing folder, such as an unplugged disk, must not empty the index.
            if self._folder.is_dir():
                library = Library.scan(self._folder, self._index_path)
            else:
                logger.error("library_folder_missing: %s", self._folder)
        except Exception:
            logger.exception("library_scan_failed")
        self._library = library

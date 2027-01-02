"""Collects what Jarvia says unasked, from several sources and from a folder of text files."""

import logging
import time
import uuid
from collections import deque
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from jarvia.ports import NoticeSource

INBOX_FOLDER_NAME = "notices"
# A notice in this inbox is said, but filed in no thread, such as a change of the connection.
UNFILED_INBOX_FOLDER_NAME = "notices-unfiled"
NOTICE_LOG_NAME = "notices.log"
LONGEST_NOTICE = 500

# How long to wait before looking again, when there was no notice.
_LOOK_INTERVAL_SECONDS = 0.1

logger = logging.getLogger(__name__)


class SeveralSources:
    """Joins several sources to one, and keeps a log of the notices for the brain to read.

    The sources take turns, so one with many notices cannot hold back the others.

    Example:
        source = SeveralSources([brain, NoticeInbox(folder / "notices")], folder / "notices.log")
        notice = source.next_notice(timeout=0.2)
    """

    def __init__(
        self,
        sources: Sequence[NoticeSource],
        log_path: Path,
        record: Callable[[NoticeSource, str], None] | None = None,
    ) -> None:
        """`record` gets each notice with the source that gave it, to file it in a thread."""
        self._sources_by_turn = deque(sources)
        self._log_path = log_path
        self._record = record
        self._failing_sources: list[NoticeSource] = []

    def next_notice(self, timeout: float) -> str | None:
        found = look_until(timeout, self._ask_each_source)
        if found is None:
            return None
        source, notice = found
        self._add_to_log(notice)
        self._record_notice(source, notice)
        return notice

    def _ask_each_source(self) -> tuple[NoticeSource, str] | None:
        for _ in range(len(self._sources_by_turn)):
            source = self._sources_by_turn[0]
            self._sources_by_turn.rotate(-1)
            notice = self._ask(source)
            if notice is not None:
                return source, notice
        return None

    def _record_notice(self, source: NoticeSource, notice: str) -> None:
        if self._record is None:
            return
        try:
            self._record(source, notice)
        except Exception:
            # The notice is still said, and it stays in the log.
            logger.exception("notice_not_recorded")

    def _ask(self, source: NoticeSource) -> str | None:
        try:
            notice = source.next_notice(0)
        except Exception:
            # Only the first failure in a row, or a broken source would fill the screen.
            if source not in self._failing_sources:
                self._failing_sources.append(source)
                logger.exception("notice_source_failed")
            return None
        if source in self._failing_sources:
            self._failing_sources.remove(source)
        return notice

    def _add_to_log(self, notice: str) -> None:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {on_one_line(notice)}\n"
        try:
            with self._log_path.open("a", encoding="utf-8", errors="replace") as log_file:
                log_file.write(line)
        except OSError as error:
            logger.error("notice_log_failed: %s", error)


class NoticeInbox:
    """Takes each `*.txt` file in a folder as one notice, the oldest first, and deletes it.

    A writer must not write the `.txt` file directly, or the inbox may take half a text.
    `write_notice` does it right.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        # Problems that were logged and still exist, so each is logged only once.
        self._logged_paths: set[Path] = set()

    def next_notice(self, timeout: float) -> str | None:
        return look_until(timeout, self._take_next_file)

    def _take_next_file(self) -> str | None:
        try:
            self._folder.mkdir(exist_ok=True)
            paths = [path for path in self._folder.iterdir() if path.name.endswith(".txt")]
        except OSError as error:
            self._log_once(self._folder, error)
            return None
        self._logged_paths.intersection_update(paths)
        for path in sorted(paths, key=_change_time_and_name):
            text = self._take(path)
            if text:
                return text
        return None

    def _take(self, path: Path) -> str | None:
        """Read and delete one file. A file that stays must not be said, or it would repeat."""
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            path.unlink()
        except FileNotFoundError:
            # Another chat on the same folder was faster, and says it.
            return None
        except OSError as error:
            self._log_once(path, error)
            return None
        return on_one_line(text)[:LONGEST_NOTICE]

    def _log_once(self, path: Path, error: OSError) -> None:
        if path not in self._logged_paths:
            self._logged_paths.add(path)
            logger.error("notice_inbox_failed: %s", error)


def write_notice(folder: Path, text: str) -> None:
    """Put a text into the inbox in this folder, for a running Jarvia to say.

    Example:
        write_notice(helper_folder / "notices", "The backup is done.")
    """
    folder.mkdir(exist_ok=True)
    # The time comes first, because two files can get the same change time.
    unfinished_path = folder / f"{time.time_ns()}-{uuid.uuid4().hex}.tmp"
    unfinished_path.write_text(text, encoding="utf-8", errors="replace")
    unfinished_path.rename(unfinished_path.with_suffix(".txt"))


def on_one_line(text: str) -> str:
    return " ".join(text.split())


def look_until[Found](timeout: float, look: Callable[[], Found | None]) -> Found | None:
    """Look again and again until there is a notice or the time is up."""
    deadline = time.monotonic() + timeout
    while True:
        notice = look()
        remaining_seconds = deadline - time.monotonic()
        if notice is not None or remaining_seconds <= 0:
            return notice
        time.sleep(min(remaining_seconds, _LOOK_INTERVAL_SECONDS))


def _change_time_and_name(path: Path) -> tuple[int, str]:
    try:
        return path.stat().st_mtime_ns, path.name
    except OSError:
        # The file is gone or cannot be looked at. Reading it reports the problem.
        return 0, path.name

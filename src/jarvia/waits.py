"""The sessions whose reply Jarvia waits for, one JSON file each in a folder.

The helper session starts and ends a wait with `jarvia wait`. Jarvia shows each wait on the
screen and says from time to time that it still waits.
"""

import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from jarvia.notices import look_until

WAITS_FOLDER_NAME = "waits"

# WaitWatch reads the folder at most this often.
_READ_INTERVAL_SECONDS = 1.0
_SECONDS_PER_MINUTE = 60

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Wait:
    session_name: str
    started_at: float
    asked: bool


def start_wait(folder: Path, session_name: str) -> None:
    """Start waiting for a reply from this session. A wait that runs already starts again.

    Example:
        start_wait(helper_folder() / "waits", "alpha")
    """
    _write_wait(folder, Wait(session_name, time.time(), asked=False))


def end_wait(folder: Path, session_name: str) -> None:
    """Stop waiting for this session. Without a wait, do nothing."""
    _wait_path(folder, session_name).unlink(missing_ok=True)


def clear_waits(folder: Path) -> None:
    """End all waits."""
    if not folder.is_dir():
        return
    for path in folder.glob("*.json"):
        path.unlink(missing_ok=True)


def open_waits(folder: Path) -> list[Wait]:
    """The waits in the folder, the oldest first. A file that cannot be read is left out."""
    if not folder.is_dir():
        return []
    waits = [wait for path in folder.glob("*.json") if (wait := _read_wait(path)) is not None]
    return sorted(waits, key=lambda wait: (wait.started_at, wait.session_name))


def waiting_line(wait: Wait, now: float) -> str:
    """The line on the screen for one wait, such as `Waiting for alpha, 3 min`."""
    minutes = int((now - wait.started_at) // _SECONDS_PER_MINUTE)
    duration = "less than 1 min" if minutes < 1 else f"{minutes} min"
    return f"Waiting for {wait.session_name}, {duration}"


class WaitWatch:
    """Says from time to time that a wait goes on, and asks once whether to keep waiting.

    `update_every_seconds = 0` switches the updates off, `ask_after_seconds = 0` the question.

    Example:
        watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900)
        notice = watch.next_notice(timeout=0.2)
    """

    def __init__(
        self,
        folder: Path,
        update_every_seconds: float,
        ask_after_seconds: float,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._folder = folder
        self._update_every_seconds = update_every_seconds
        self._ask_after_seconds = ask_after_seconds
        self._clock = clock
        self._last_read_at: float | None = None
        self._waits: list[Wait] = []
        # For each wait, by session name and start time: the number of the last update said.
        self._updates_said: dict[tuple[str, float], int] = {}
        # The waits already asked about, by session name and start time. Kept here as well as in
        # the file, so a failed write does not bring the question back.
        self._asked: set[tuple[str, float]] = set()

    def next_notice(self, timeout: float) -> str | None:
        return look_until(timeout, self._next_notice_now)

    def _next_notice_now(self) -> str | None:
        now = self._clock()
        self._read_folder_if_due(now)
        for wait in self._waits:
            notice = self._notice_for(wait, now)
            if notice is not None:
                return notice
        return None

    def _read_folder_if_due(self, now: float) -> None:
        if self._last_read_at is not None and now - self._last_read_at < _READ_INTERVAL_SECONDS:
            return
        self._last_read_at = now
        try:
            self._waits = open_waits(self._folder)
        except OSError as error:
            logger.error("waits_not_read: %s", error)
            self._waits = []
        open_keys = {(wait.session_name, wait.started_at) for wait in self._waits}
        self._updates_said = {
            key: count for key, count in self._updates_said.items() if key in open_keys
        }
        self._asked &= open_keys

    def _notice_for(self, wait: Wait, now: float) -> str | None:
        key = (wait.session_name, wait.started_at)
        if wait.asked or key in self._asked:
            return None
        age_seconds = now - wait.started_at
        if 0 < self._ask_after_seconds <= age_seconds:
            self._mark_asked(wait)
            return (
                f"No answer from {wait.session_name} after "
                f"{_minutes_text(self._ask_after_seconds)}. Shall I keep waiting?"
            )
        if self._update_every_seconds <= 0:
            return None
        updates_due = int(age_seconds // self._update_every_seconds)
        if updates_due <= self._updates_said.get(key, 0):
            return None
        self._updates_said[key] = updates_due
        return f"Still waiting for {wait.session_name}, {_minutes_text(age_seconds)} now."

    def _mark_asked(self, wait: Wait) -> None:
        self._asked.add((wait.session_name, wait.started_at))
        asked_wait = Wait(wait.session_name, wait.started_at, asked=True)
        self._waits = [asked_wait if open_wait == wait else open_wait for open_wait in self._waits]
        # Only while the wait still exists, or the question would bring an ended wait back.
        if _wait_path(self._folder, wait.session_name).exists():
            try:
                _write_wait(self._folder, asked_wait)
            except OSError as error:
                logger.error("wait_not_marked_asked: %s", error)


def _minutes_text(seconds: float) -> str:
    minutes = int(seconds // _SECONDS_PER_MINUTE)
    if minutes < 1:
        return "less than a minute"
    if minutes == 1:
        return "1 minute"
    return f"{minutes} minutes"


def _write_wait(folder: Path, wait: Wait) -> None:
    folder.mkdir(exist_ok=True)
    content = {"session": wait.session_name, "started_at": wait.started_at, "asked": wait.asked}
    # Written aside and renamed, so a reader never sees half a file.
    path = _wait_path(folder, wait.session_name)
    unfinished_path = folder / f"{path.stem}-{uuid.uuid4().hex}.tmp"
    unfinished_path.write_text(json.dumps(content), encoding="utf-8")
    unfinished_path.rename(path)


def _read_wait(path: Path) -> Wait | None:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        return Wait(str(content["session"]), float(content["started_at"]), bool(content["asked"]))
    except FileNotFoundError:
        # The wait ended while the folder was read.
        return None
    except (ValueError, KeyError, TypeError) as error:
        logger.error("wait_file_unusable: %s: %s", path.name, error)
        return None


def _wait_path(folder: Path, session_name: str) -> Path:
    return folder / f"{session_file_name(session_name)}.json"


def session_file_name(session_name: str) -> str:
    """The name of a file for this session, without the ending: only letters, digits, - and _."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", session_name)

"""The Claude Code sessions that run on this machine, read from `claude agents --json`.

Reading them needs no turn of the helper, so the board shows a new session of this machine
within seconds.
"""

import json
import logging
import subprocess
import threading
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from jarvia.session_board import LocalActivity, LocalSession, mark_local_seen

READ_TIMEOUT_SECONDS = 5
_STOP_TIMEOUT_SECONDS = 10

logger = logging.getLogger(__name__)


class _FailureLog:
    """Logs `local_sessions_not_read` once, and again only after a read that worked."""

    def __init__(self) -> None:
        self._is_failing = False

    def report(self, reason: str) -> None:
        if not self._is_failing:
            logger.error("local_sessions_not_read: %s", reason)
        self._is_failing = True

    def clear(self) -> None:
        self._is_failing = False


_failure_log = _FailureLog()


def read_local_sessions(
    command: str,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> list[LocalSession] | None:
    """The named sessions on this machine, also Jarvia's own, or None when they cannot be read.

    A background session that does not work has `is_shown` False: `claude` lists such a session
    for months after it ended.

    `command` is the `claude` command of the `[brain]` settings.

    Example:
        sessions = read_local_sessions("claude")
    """
    output = _agents_output(command, run)
    entries = _entries(output) if output is not None else None
    if entries is None:
        return None
    _failure_log.clear()
    return [
        LocalSession(entry["name"], _folder_of(entry), _activity_of(entry), _is_shown(entry))
        for entry in entries
        if _has_name(entry)
    ]


@dataclass(frozen=True)
class RunningSession:
    """One named session of this machine, with what it takes to stop it."""

    name: str
    folder: str | None
    process_id: int | None
    background_id: str | None
    session_id: str | None = None
    status: str | None = None

    @property
    def is_idle(self) -> bool:
        """True when an interactive session waits for the next line and asks nothing."""
        return self.status == "idle"


def read_running_sessions(
    command: str,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> list[RunningSession] | None:
    """The named sessions on this machine with their process or background id, or None.

    None means that the list cannot be read. `command` is the `claude` command of the
    `[brain]` settings.

    Example:
        sessions = read_running_sessions("claude")
    """
    output = _agents_output(command, run)
    entries = _entries(output) if output is not None else None
    if entries is None:
        return None
    _failure_log.clear()
    return [
        RunningSession(
            entry["name"],
            _folder_of(entry),
            _process_id_of(entry),
            _background_id_of(entry),
            _session_id_of(entry),
            _status_of(entry),
        )
        for entry in entries
        if _has_name(entry)
    ]


class LocalSessionWatch:
    """Puts the sessions of this machine on the board every few seconds, in a thread of its own.

    A session whose folder is one of `own_folders` is one of Jarvia's own, and gets no card.
    Neither does a session that is not shown.
    When `read_sessions` gives None, the board stays as it is.

    Example:
        watch = LocalSessionWatch(
            lambda: read_local_sessions("claude"), board_folder, 5, own_folders=[helper_folder()]
        )
        watch.start()
        watch.stop()
    """

    def __init__(
        self,
        read_sessions: Callable[[], list[LocalSession] | None],
        board_folder: Path,
        every_seconds: float,
        own_folders: Collection[Path],
    ) -> None:
        self._read_sessions = read_sessions
        self._board_folder = board_folder
        self._every_seconds = every_seconds
        self._own_folders = {comparable_folder(folder) for folder in own_folders}
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="local-sessions", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def look_once(self) -> None:
        """Read the sessions once and put them on the board. The thread calls this."""
        sessions = self._read_sessions()
        if sessions is None:
            return
        owner_sessions = []
        names_without_a_card = []
        for session in sessions:
            is_own = comparable_folder(session.folder) in self._own_folders
            if is_own or not session.is_shown:
                names_without_a_card.append(session.name)
            else:
                owner_sessions.append(session)
        try:
            mark_local_seen(self._board_folder, owner_sessions, names_without_a_card)
        except OSError:
            # The next round tries again.
            logger.exception("local_sessions_not_written")

    def _watch(self) -> None:
        self.look_once()
        while not self._must_stop.wait(self._every_seconds):
            self.look_once()


def _agents_output(command: str, run: Callable[..., subprocess.CompletedProcess]) -> str | None:
    try:
        finished = run(
            [command, "agents", "--json"],
            capture_output=True,
            text=True,
            timeout=READ_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as error:
        _failure_log.report(f"{type(error).__name__}: {error}")
        return None
    if finished.returncode != 0:
        _failure_log.report(f"exit code {finished.returncode}")
        return None
    return finished.stdout


def _entries(output: str) -> list | None:
    try:
        entries = json.loads(output)
    except ValueError as error:
        _failure_log.report(f"no JSON: {error}")
        return None
    if not isinstance(entries, list):
        _failure_log.report("no JSON array")
        return None
    return entries


def _has_name(entry: object) -> bool:
    return isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"] != ""


def _folder_of(entry: dict) -> str | None:
    folder = entry.get("cwd")
    return folder if isinstance(folder, str) else None


def _process_id_of(entry: dict) -> int | None:
    process_id = entry.get("pid")
    # A JSON `true` is a Python bool, which is also an int.
    if isinstance(process_id, int) and not isinstance(process_id, bool):
        return process_id
    return None


def _background_id_of(entry: dict) -> str | None:
    background_id = entry.get("id")
    if entry.get("kind") == "background" and isinstance(background_id, str):
        return background_id
    return None


def _session_id_of(entry: dict) -> str | None:
    session_id = entry.get("sessionId")
    return session_id if isinstance(session_id, str) and session_id != "" else None


def _status_of(entry: dict) -> str | None:
    status = entry.get("status")
    return status if isinstance(status, str) else None


# An interactive entry has `status`, a background entry has `state`. Checked in this order.
_ACTIVITY_BY_KEY_AND_VALUE = [
    (("status", "busy"), LocalActivity.BUSY),
    (("state", "working"), LocalActivity.BUSY),
]


def _is_shown(entry: dict) -> bool:
    # An entry without `kind` counts as interactive.
    return entry.get("kind") != "background" or entry.get("state") == "working"


def _activity_of(entry: dict) -> LocalActivity:
    for (key, value), activity in _ACTIVITY_BY_KEY_AND_VALUE:
        if entry.get(key) == value:
            return activity
    return LocalActivity.QUIET


def comparable_folder(folder: object) -> str | None:
    if not isinstance(folder, str | Path):
        return None
    # A link such as /tmp on macOS would otherwise hide that two folders are the same.
    return str(Path(folder).resolve())

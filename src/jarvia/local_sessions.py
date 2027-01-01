"""The Claude Code sessions that run on this machine, read from `claude agents --json`.

Reading them needs no turn of the helper, so the board shows a new session of this machine
within seconds.
"""

import json
import logging
import subprocess
import threading
from collections.abc import Callable, Collection
from pathlib import Path

from jarvia.session_board import mark_local_seen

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


def local_session_names(
    command: str,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    excluded_folders: Collection[Path] = (),
) -> list[str] | None:
    """The names of the sessions on this machine, or None when they cannot be read.

    `command` is the `claude` command of the `[brain]` settings. A session whose folder is one
    of `excluded_folders` is left out, so that Jarvia's own processes get no card.

    Example:
        names = local_session_names("claude", excluded_folders=[helper_folder()])
    """
    output = _agents_output(command, run)
    entries = _entries(output) if output is not None else None
    if entries is None:
        return None
    _failure_log.clear()
    excluded = {_comparable_folder(folder) for folder in excluded_folders}
    return [
        entry["name"]
        for entry in entries
        if _has_name(entry) and _comparable_folder(entry.get("cwd")) not in excluded
    ]


class LocalSessionWatch:
    """Puts the sessions of this machine on the board every few seconds, in a thread of its own.

    When `read_names` gives None, the board stays as it is.

    Example:
        watch = LocalSessionWatch(lambda: local_session_names("claude"), board_folder, 5)
        watch.start()
        watch.stop()
    """

    def __init__(
        self,
        read_names: Callable[[], list[str] | None],
        board_folder: Path,
        every_seconds: float,
    ) -> None:
        self._read_names = read_names
        self._board_folder = board_folder
        self._every_seconds = every_seconds
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="local-sessions", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def look_once(self) -> None:
        """Read the sessions once and put them on the board. The thread calls this."""
        names = self._read_names()
        if names is None:
            return
        try:
            mark_local_seen(self._board_folder, names)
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


def _comparable_folder(folder: object) -> str | None:
    if not isinstance(folder, str | Path):
        return None
    # A link such as /tmp on macOS would otherwise hide that two folders are the same.
    return str(Path(folder).resolve())

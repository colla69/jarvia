"""Threads of what happened, one JSON Lines file for each context in a folder.

One thread holds the mail, one the updates and service notices, one each session, one each
topic of free talk and one everything else. The window and the helper read the same threads.
"""

import json
import logging
import os
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path

from jarvia.notices import LONGEST_NOTICE, on_one_line
from jarvia.sessions import comparable_name, same_name
from jarvia.waits import session_file_name

THREADS_FOLDER_NAME = "threads"
MAIL_THREAD = "mail"
UPDATES_THREAD = "updates"
GENERAL_THREAD = "general"

# A thread with more lines than this is cut to its last KEPT_LINES lines.
LONGEST_THREAD = 400
KEPT_LINES = 200

_GITIGNORE_LINE = f"{THREADS_FOLDER_NAME}/"

logger = logging.getLogger(__name__)


class LineAuthor(Enum):
    OWNER = "owner"
    JARVIA = "jarvia"
    NOTICE = "notice"


@dataclass(frozen=True)
class ThreadLine:
    said_at: datetime
    author: LineAuthor
    text: str


@dataclass(frozen=True)
class Thread:
    title: str
    newest_line: ThreadLine
    line_count: int


def session_thread_title(session_name: str) -> str:
    return f"session {session_name}"


def add_line(
    folder: Path, title: str, author: LineAuthor, text: str, now: datetime | None = None
) -> None:
    """Append one line to the thread with this title, and create the folder if it is missing.

    Example:
        add_line(helper_folder() / "threads", "mail", LineAuthor.NOTICE, "Two new mails.")
    """
    if not folder.is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        _ignore_threads_in_git(folder.parent / ".gitignore")
    said_at = now or datetime.now()
    content = {
        "thread": title,
        "at": said_at.isoformat(timespec="seconds"),
        "who": author.value,
        "text": on_one_line(text)[:LONGEST_NOTICE],
    }
    path = _thread_path(folder, title)
    # One write call, so two writers at once do not mix their lines.
    with path.open("a", encoding="utf-8") as thread_file:
        thread_file.write(json.dumps(content, ensure_ascii=False) + "\n")
    _cut_a_long_thread(path)


def threads(folder: Path) -> list[Thread]:
    """Every thread in the folder, the one with the newest line first."""
    found = []
    for path in _thread_paths(folder):
        named_lines = _read_named_lines(path)
        if named_lines:
            title, newest_line = named_lines[-1]
            found.append(Thread(title, newest_line, len(named_lines)))
    return sorted(found, key=lambda thread: thread.newest_line.said_at, reverse=True)


def lines_of(folder: Path, title: str, count: int) -> list[ThreadLine]:
    """The last `count` lines of the thread with this title, the oldest first."""
    named_lines = _read_named_lines(_thread_path(folder, title))
    own_lines = [line for line_title, line in named_lines if same_name(line_title, title)]
    return own_lines[-count:] if count > 0 else []


def remove_old_threads(folder: Path, older_than_days: int = 7, now: datetime | None = None) -> None:
    """Delete each thread whose newest line is older than this many days."""
    oldest_kept = (now or datetime.now()) - timedelta(days=older_than_days)
    for path in _thread_paths(folder):
        named_lines = _read_named_lines(path)
        if not named_lines or named_lines[-1][1].said_at < oldest_kept:
            path.unlink(missing_ok=True)


def delete_thread(folder: Path, title: str) -> None:
    """Remove the thread with this title and all its lines. Without such a thread, do nothing.

    A later `add_line` with the same title starts the thread anew and empty.
    """
    _thread_path(folder, title).unlink(missing_ok=True)


def thread_for_text(text: str, session_names: Iterable[str], fallback: str) -> str:
    """The thread of the session that the text names, or `fallback` if it names none.

    The longest name wins, so "alpha two" beats "alpha". A name counts only as whole words.
    """
    for session_name in sorted(session_names, key=len, reverse=True):
        whole_words = rf"(?<!\w){re.escape(session_name)}(?!\w)"
        if session_name and re.search(whole_words, text, re.IGNORECASE):
            return session_thread_title(session_name)
    return fallback


def _thread_path(folder: Path, title: str) -> Path:
    # Titles that `same_name` takes as equal share one file.
    return folder / f"{session_file_name(comparable_name(title))}.jsonl"


def _thread_paths(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return list(folder.glob("*.jsonl"))


def _read_named_lines(path: Path) -> list[tuple[str, ThreadLine]]:
    """Each readable line of a thread file with its title. A broken line is logged once."""
    try:
        raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []
    named_lines = []
    broken_line_logged = False
    for raw_line in raw_lines:
        try:
            content = json.loads(raw_line)
            named_lines.append(
                (
                    str(content["thread"]),
                    ThreadLine(
                        datetime.fromisoformat(content["at"]),
                        LineAuthor(content["who"]),
                        str(content["text"]),
                    ),
                )
            )
        except (ValueError, KeyError, TypeError) as error:
            if not broken_line_logged:
                broken_line_logged = True
                logger.warning("thread_line_not_readable: %s: %s", path.name, error)
    return named_lines


def _cut_a_long_thread(path: Path) -> None:
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    if len(raw_lines) <= LONGEST_THREAD:
        return
    # Written beside and renamed, so a reader never sees half a file.
    unfinished_path = path.with_name(f"{path.stem}-{uuid.uuid4().hex}.tmp")
    unfinished_path.write_text("".join(raw_lines[-KEPT_LINES:]), encoding="utf-8")
    os.replace(unfinished_path, path)


def _ignore_threads_in_git(gitignore: Path) -> None:
    """Keep the threads out of the helper's git, also in a folder made by an older Jarvia."""
    try:
        current_text = gitignore.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    if _GITIGNORE_LINE in current_text.splitlines():
        return
    separator = "" if current_text.endswith("\n") or not current_text else "\n"
    with gitignore.open("a", encoding="utf-8") as gitignore_file:
        gitignore_file.write(f"{separator}{_GITIGNORE_LINE}\n")

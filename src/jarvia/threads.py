"""Threads of what happened, one JSON Lines file for each context in a folder.

One thread holds the mail, one the updates and service notices, one each session, one each
topic of free talk and one everything else. The window and the helper read the same threads.
"""

import contextlib
import fcntl
import json
import logging
import os
import re
import uuid
from collections.abc import Iterable, Iterator, Sequence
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

# Every writer holds a lock on this file, so a line appended while a file is rewritten stays.
LOCK_FILE_NAME = "threads.lock"
RENAMES_FILE_NAME = "renames.json"
KEPT_RENAMES = 50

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


@dataclass(frozen=True)
class TalkLine:
    """A line of the owner or of Jarvia, with the title of the thread that holds it."""

    title: str
    line: ThreadLine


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
    line = ThreadLine(now or datetime.now(), author, on_one_line(text)[:LONGEST_NOTICE])
    path = _thread_path(folder, title)
    with _writing(folder):
        with path.open("a", encoding="utf-8") as thread_file:
            thread_file.write(_raw_line(title, line))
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


def newest_talk(folder: Path, count: int) -> list[TalkLine]:
    """The last `count` lines of the owner and of Jarvia over all threads, the oldest first.

    A notice is not talk, so it is left out.

    Example:
        newest_talk(folder, 4)  # [TalkLine("printer access", ThreadLine(..., OWNER, ...)), ...]
    """
    if count <= 0:
        return []
    talk = [
        TalkLine(title, line)
        for path in _thread_paths(folder)
        for title, line in _read_named_lines(path)
        if line.author in (LineAuthor.OWNER, LineAuthor.JARVIA)
    ]
    # The sort is stable, so an answer of the same second stays after the line it answers.
    talk.sort(key=lambda talk_line: talk_line.line.said_at)
    return talk[-count:]


def remove_old_threads(folder: Path, older_than_days: int = 7, now: datetime | None = None) -> None:
    """Delete each thread whose newest line is older than this many days."""
    oldest_kept = (now or datetime.now()) - timedelta(days=older_than_days)
    with _writing(folder):
        for path in _thread_paths(folder):
            named_lines = _read_named_lines(path)
            if not named_lines or named_lines[-1][1].said_at < oldest_kept:
                path.unlink(missing_ok=True)


def delete_thread(folder: Path, title: str) -> None:
    """Remove the thread with this title and all its lines. Without such a thread, do nothing.

    A later `add_line` with the same title starts the thread anew and empty.
    """
    with _writing(folder):
        _thread_path(folder, title).unlink(missing_ok=True)


def move_lines(folder: Path, from_title: str, lines: Sequence[ThreadLine], to_title: str) -> int:
    """Move each of these lines that the thread `from_title` still holds to `to_title`.

    A line is found by its time, author and text. The target stays in time order, and a source
    without lines left is removed. Return how many lines moved.

    Example:
        move_lines(folder, "general", [line], "session alpha-94")  # 1
    """
    if _thread_path(folder, from_title) == _thread_path(folder, to_title):
        return 0
    with _writing(folder):
        return _move_lines(folder, from_title, lines, to_title)


def rename_thread(folder: Path, old_title: str, new_title: str) -> None:
    """Give every line of the thread `old_title` the title `new_title`, and note the rename.

    When a thread `new_title` exists, the two become one thread in time order.
    """
    with _writing(folder):
        if _thread_path(folder, old_title) == _thread_path(folder, new_title):
            return
        old_lines = [line for _, line in _read_named_lines(_thread_path(folder, old_title))]
        if not old_lines:
            return
        _move_lines(folder, old_title, old_lines, new_title)
        _note_rename(folder, old_title, new_title)


def renamed_title(folder: Path, title: str) -> str | None:
    """The title that this thread has now, or None when it was never renamed.

    Several renames in a row are followed to the last one.
    """
    current_title = title
    for rename in _read_renames(folder):
        if same_name(rename["from"], current_title):
            current_title = rename["to"]
    return None if same_name(current_title, title) else current_title


def thread_for_text(text: str, session_names: Iterable[str], fallback: str) -> str:
    """The thread of the session that the text names, or `fallback` if it names none.

    The longest name wins, so "alpha two" beats "alpha". A name counts only as whole words.
    When no whole name is in the text, the stem of a name counts when it is the stem of only
    one session: "alpha" finds "alpha-94".
    """
    names = [name for name in session_names if name]
    for session_name in sorted(names, key=len, reverse=True):
        if _holds_whole_words(text, session_name):
            return session_thread_title(session_name)
    # Two sessions of the same stem both count, so neither wins.
    sessions_named_by_stem = [
        name for name in names if (stem := _name_stem(name)) and _holds_whole_words(text, stem)
    ]
    if len(sessions_named_by_stem) == 1:
        return session_thread_title(sessions_named_by_stem[0])
    return fallback


def _holds_whole_words(text: str, words: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text, re.IGNORECASE) is not None


def _name_stem(session_name: str) -> str | None:
    """The name without its last part, when that part holds a digit: "alpha-94" gives "alpha"."""
    parts = re.fullmatch(r"(.*\S)[ _-]([^ _-]*\d[^ _-]*)", session_name.strip())
    return parts.group(1) if parts else None


@contextlib.contextmanager
def _writing(folder: Path) -> Iterator[None]:
    """Hold the lock of the threads folder, so that one writer at a time changes its files.

    `fcntl.flock` works on Linux and macOS. Without the folder there is nothing to change.
    """
    if not folder.is_dir():
        yield
        return
    with (folder / LOCK_FILE_NAME).open("a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def _move_lines(folder: Path, from_title: str, lines: Sequence[ThreadLine], to_title: str) -> int:
    """`move_lines` for a caller that holds the lock already."""
    source_path = _thread_path(folder, from_title)
    target_path = _thread_path(folder, to_title)
    wanted_lines = list(lines)
    kept_raw_lines = []
    moved_lines = []
    for raw_line in _read_raw_lines(source_path):
        named_line = _parsed_line(raw_line)
        if named_line is not None and named_line[1] in wanted_lines:
            wanted_lines.remove(named_line[1])
            moved_lines.append(named_line[1])
        else:
            kept_raw_lines.append(raw_line)
    if not moved_lines:
        return 0
    moved_raw_lines = [_raw_line(to_title, line) for line in moved_lines]
    # The target first, so that a failure in between doubles a line and never loses one.
    _write_beside_and_rename(
        target_path, _in_time_order(_read_raw_lines(target_path) + moved_raw_lines)
    )
    _cut_a_long_thread(target_path)
    if kept_raw_lines:
        _write_beside_and_rename(source_path, kept_raw_lines)
    else:
        source_path.unlink(missing_ok=True)
    return len(moved_lines)


def _in_time_order(raw_lines: list[str]) -> list[str]:
    """The lines sorted by time. Lines of the same second, and unreadable ones, keep their order.

    An unreadable line sorts with the line before it.
    """
    timed_lines = []
    last_time = datetime.min
    for raw_line in raw_lines:
        named_line = _parsed_line(raw_line)
        if named_line is not None:
            last_time = named_line[1].said_at
        timed_lines.append((last_time, raw_line))
    # The sort is stable, so lines of the same time keep their order.
    return [raw_line for _, raw_line in sorted(timed_lines, key=lambda timed: timed[0])]


def _note_rename(folder: Path, old_title: str, new_title: str) -> None:
    renames = _read_renames(folder)
    renames.append(
        {"from": old_title, "to": new_title, "at": datetime.now().isoformat(timespec="seconds")}
    )
    content = json.dumps(renames[-KEPT_RENAMES:], ensure_ascii=False, indent=1) + "\n"
    _write_beside_and_rename(folder / RENAMES_FILE_NAME, [content])


def _read_renames(folder: Path) -> list[dict[str, str]]:
    try:
        content = json.loads((folder / RENAMES_FILE_NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except ValueError:
        logger.warning("thread_renames_not_readable")
        return []
    if not isinstance(content, list):
        return []
    return [
        rename
        for rename in content
        if isinstance(rename, dict)
        and isinstance(rename.get("from"), str)
        and isinstance(rename.get("to"), str)
    ]


def _thread_path(folder: Path, title: str) -> Path:
    # Titles that `same_name` takes as equal share one file.
    return folder / f"{session_file_name(comparable_name(title))}.jsonl"


def _thread_paths(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return list(folder.glob("*.jsonl"))


def _read_named_lines(path: Path) -> list[tuple[str, ThreadLine]]:
    """Each readable line of a thread file with its title. A broken line is logged once."""
    named_lines = []
    broken_line_logged = False
    for raw_line in _read_raw_lines(path):
        named_line = _parsed_line(raw_line)
        if named_line is not None:
            named_lines.append(named_line)
        elif not broken_line_logged:
            broken_line_logged = True
            logger.warning("thread_line_not_readable: %s", path.name)
    return named_lines


def _read_raw_lines(path: Path) -> list[str]:
    """The lines of a thread file, each with its line break."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    # A last line without its line break gets one, so that a line after it stays apart.
    return [raw_line.rstrip("\r\n") + "\n" for raw_line in text.splitlines()]


def _parsed_line(raw_line: str) -> tuple[str, ThreadLine] | None:
    """The title and the line of one line of a thread file, or None when it is broken."""
    try:
        content = json.loads(raw_line)
        return (
            str(content["thread"]),
            ThreadLine(
                datetime.fromisoformat(content["at"]),
                LineAuthor(content["who"]),
                str(content["text"]),
            ),
        )
    except (ValueError, KeyError, TypeError):
        return None


def _raw_line(title: str, line: ThreadLine) -> str:
    content = {
        "thread": title,
        "at": line.said_at.isoformat(timespec="seconds"),
        "who": line.author.value,
        "text": line.text,
    }
    # One line in one write call, so two writers at once do not mix their lines.
    return json.dumps(content, ensure_ascii=False) + "\n"


def _cut_a_long_thread(path: Path) -> None:
    raw_lines = _read_raw_lines(path)
    if len(raw_lines) > LONGEST_THREAD:
        _write_beside_and_rename(path, raw_lines[-KEPT_LINES:])


def _write_beside_and_rename(path: Path, raw_lines: list[str]) -> None:
    # Written beside and renamed, so a reader never sees half a file.
    unfinished_path = path.with_name(f"{path.stem}-{uuid.uuid4().hex}.tmp")
    unfinished_path.write_text("".join(raw_lines), encoding="utf-8")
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

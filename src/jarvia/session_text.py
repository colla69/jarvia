"""The conversation of a Claude Code session of this machine, read from its session file.

An interactive session writes each turn to `projects/<folder>/<session id>.jsonl` in the
Claude folder, one JSON object per line. The file is no documented interface, so the reader
skips what it does not know and never fails on a line. Jarvia only reads the file.
"""

import json
import logging
import os
import re
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import BinaryIO

MOST_TEXT_LINES = 500
# A session without a file may still get one, but that is rare, so a slow look is enough.
FILE_SEARCH_SECONDS = 5.0
CLAUDE_FOLDER_VARIABLE = "CLAUDE_CONFIG_DIR"
STEP_DETAIL_LENGTH = 80
# The first of these that the input of a tool call has tells what the call does.
STEP_DETAIL_KEYS = ("description", "file_path", "pattern", "command")
_SESSION_ID = re.compile(r"[0-9a-fA-F-]+")

logger = logging.getLogger(__name__)


class TextKind(Enum):
    OWNER = "owner"  # typed by the owner in the session itself
    MESSAGE = "message"  # sent to the session by another session, such as Jarvia's helper
    SESSION = "session"  # what the session wrote
    STEPS = "steps"  # tool calls of the session


@dataclass(frozen=True)
class SessionTextLine:
    kind: TextKind
    said_at: datetime | None  # local time
    text: str
    # The model that wrote a line of the session, or "" when the file does not name it.
    model: str = ""


def newest_model_of(lines: list[SessionTextLine]) -> str:
    """The model of the newest line that names one, or "" when no line does.

    Example:
        newest_model_of(text_lines_of(raw_lines))  # "claude-sonnet-5-5"
    """
    newest_answer = newest_answer_of(lines)
    return "" if newest_answer is None else newest_answer.model


def newest_answer_of(lines: list[SessionTextLine]) -> SessionTextLine | None:
    """The newest line that names its model, or None when no line does.

    Example:
        newest_answer_of(text_lines_of(raw_lines)).model  # "claude-sonnet-5-5"
    """
    for line in reversed(lines):
        if line.model:
            return line
    return None


def text_lines_of(raw_lines: Iterable[str]) -> list[SessionTextLine]:
    """The text lines of the lines of a session file, in the order of the file.

    Example:
        lines = text_lines_of(session_file.read_text().splitlines())
    """
    builder = _TextLineBuilder()
    for raw_line in raw_lines:
        builder.add(raw_line)
    return builder.lines


def find_session_file(session_id: str, claude_folder: Path) -> Path | None:
    """The one file `projects/*/<session_id>.jsonl` in the Claude folder, or None.

    Example:
        path = find_session_file("11111111-1111-4111-8111-111111111111", claude_folder())
    """
    # Only these signs, so that the id can never become a part of a path pattern.
    if not _SESSION_ID.fullmatch(session_id):
        return None
    found = list((claude_folder / "projects").glob(f"*/{session_id}.jsonl"))
    return found[0] if len(found) == 1 else None


def claude_folder() -> Path:
    """The folder of Claude Code: `CLAUDE_CONFIG_DIR` when it is set, or `~/.claude`."""
    configured = os.environ.get(CLAUDE_FOLDER_VARIABLE)
    return Path(configured) if configured else Path.home() / ".claude"


class SessionTextWatch:
    """Follows the session file of one session at a time, in a daemon thread of its own.

    `find_file` gives the file of a session name, or None. `on_lines` gets all text lines,
    at most the last `MOST_TEXT_LINES`, at the start and each time they change, or None when
    the session has no file. It is called in the watch's thread.

    Example:
        watch = SessionTextWatch(find_file)
        watch.start("alpha", show_lines)
        watch.stop()
    """

    def __init__(self, find_file: Callable[[str], Path | None], every_seconds: float = 1.0) -> None:
        self._find_file = find_file
        self._every_seconds = every_seconds
        self._follow: _Follow | None = None

    def start(
        self, session_name: str, on_lines: Callable[[list[SessionTextLine] | None], None]
    ) -> None:
        self.stop()
        find_file = self._find_file
        self._follow = _Follow(lambda: find_file(session_name), on_lines, self._every_seconds)
        self._follow.start()

    def stop(self) -> None:
        """End the watch. After this, `on_lines` is not called again."""
        if self._follow is not None:
            self._follow.stop()
            self._follow = None


class _Follow:
    """One watch of one session, from `start` to `stop`."""

    def __init__(
        self,
        find_file: Callable[[], Path | None],
        on_lines: Callable[[list[SessionTextLine] | None], None],
        every_seconds: float,
    ) -> None:
        self._find_file = find_file
        self._on_lines = on_lines
        self._every_seconds = every_seconds
        self._must_stop = threading.Event()
        # Held while `on_lines` runs, so that nothing arrives once `stop` has returned.
        self._handing_over = threading.Lock()
        self._error_is_logged = False
        self._thread = threading.Thread(target=self._watch, name="session-text", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        # No join: the window calls this on its own thread, and the watch thread can sit
        # in `claude agents --json` for seconds. The lock alone keeps `on_lines` silent
        # after this returns; the daemon thread ends at its next check.
        with self._handing_over:
            self._must_stop.set()

    def _watch(self) -> None:
        has_said_there_is_no_file = False
        while not self._must_stop.is_set():
            path = self._found_file()
            if path is None:
                if not has_said_there_is_no_file:
                    self._hand_over(None)
                    has_said_there_is_no_file = True
                self._must_stop.wait(FILE_SEARCH_SECONDS)
                continue
            has_said_there_is_no_file = False
            self._follow_file(path)

    def _found_file(self) -> Path | None:
        try:
            return self._find_file()
        except Exception as error:
            self._log_error(error)
            return None

    def _follow_file(self, path: Path) -> None:
        """Read the file as it grows. Return when it is gone or the watch ends."""
        reader = _GrowingFileReader(path)
        has_handed_over = False
        while not self._must_stop.is_set():
            try:
                changed = reader.read_what_was_added()
            except FileNotFoundError:
                return
            except Exception as error:
                self._log_error(error)
                changed = False
            if changed or not has_handed_over:
                self._hand_over(reader.lines)
                has_handed_over = True
            self._must_stop.wait(self._every_seconds)

    def _hand_over(self, lines: list[SessionTextLine] | None) -> None:
        with self._handing_over:
            if not self._must_stop.is_set():
                self._on_lines(lines)

    def _log_error(self, error: Exception) -> None:
        if not self._error_is_logged:
            # Only the kind of error: a message could hold text of the session.
            logger.error("session_text_not_read: %s", type(error).__name__)
            self._error_is_logged = True


class _GrowingFileReader:
    """Reads only what was added to a file, up to its last complete line."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._read_up_to = 0
        self._builder = _TextLineBuilder()

    @property
    def lines(self) -> list[SessionTextLine]:
        return self._builder.lines

    def read_what_was_added(self) -> bool:
        """Read the new complete lines. Return whether the text lines changed."""
        size = self._path.stat().st_size
        if size < self._read_up_to:
            had_lines = bool(self._builder.lines)
            self._read_up_to = 0
            self._builder = _TextLineBuilder()
            return had_lines or self._read_from_the_place_before(size)
        return self._read_from_the_place_before(size)

    def _read_from_the_place_before(self, size: int) -> bool:
        if size == self._read_up_to:
            return False
        with self._path.open("rb") as opened:
            added = _bytes_between(opened, self._read_up_to, size)
        last_line_end = added.rfind(b"\n")
        if last_line_end < 0:
            return False
        self._read_up_to += last_line_end + 1
        lines_before = self._builder.lines
        for raw_line in added[:last_line_end].split(b"\n"):
            self._builder.add(raw_line.decode("utf-8", errors="replace"))
        self._builder.keep_the_last(MOST_TEXT_LINES)
        return self._builder.lines != lines_before


def _bytes_between(opened: BinaryIO, start: int, end: int) -> bytes:
    opened.seek(start)
    return opened.read(end - start)


class _TextLineBuilder:
    """Turns the lines of a session file into text lines, one line after the other."""

    def __init__(self) -> None:
        self._lines: list[SessionTextLine] = []
        # The tool calls of the steps line at the end, while no other line followed it.
        self._step_count = 0

    @property
    def lines(self) -> list[SessionTextLine]:
        return list(self._lines)

    def keep_the_last(self, count: int) -> None:
        del self._lines[:-count]

    def add(self, raw_line: str) -> None:
        entry = _entry_of(raw_line)
        if entry is None:
            return
        said_at = _local_time_of(entry.get("timestamp"))
        if entry["type"] == "user":
            kind = _user_kind_of(entry)
            if kind is not None:
                for text in _texts_of(_content_of(entry)):
                    self._add_text(kind, said_at, text)
            return
        model = _model_of(entry)
        for block in _blocks_of(_content_of(entry)):
            if block.get("type") == "text":
                self._add_text(TextKind.SESSION, said_at, block.get("text"), model)
            elif block.get("type") == "tool_use":
                self._add_step(said_at, block, model)

    def _add_text(
        self, kind: TextKind, said_at: datetime | None, text: object, model: str = ""
    ) -> None:
        if not isinstance(text, str) or not text.strip():
            return
        # A user text such as `<system-reminder>` or `<command-name>` is no line of the owner.
        if kind == TextKind.OWNER and text.lstrip().startswith("<"):
            return
        self._lines.append(SessionTextLine(kind, said_at, text, model))
        self._step_count = 0

    def _add_step(self, said_at: datetime | None, block: dict, model: str) -> None:
        last_step = _step_text(block)
        if self._step_count == 0:
            self._step_count = 1
            self._lines.append(
                SessionTextLine(TextKind.STEPS, said_at, f"1 step: {last_step}", model)
            )
            return
        self._step_count += 1
        first_line = self._lines[-1]
        self._lines[-1] = SessionTextLine(
            TextKind.STEPS,
            first_line.said_at,
            f"{self._step_count} steps, last: {last_step}",
            model or first_line.model,
        )


def _entry_of(raw_line: str) -> dict | None:
    """The JSON object of a `user` or `assistant` line of the main conversation, or None."""
    try:
        entry = json.loads(raw_line)
    except ValueError:
        return None
    if not isinstance(entry, dict) or entry.get("isSidechain") is True:
        return None
    if entry.get("type") not in ("user", "assistant"):
        return None
    return entry


def _user_kind_of(entry: dict) -> TextKind | None:
    origin = entry.get("origin")
    origin_kind = origin.get("kind") if isinstance(origin, dict) else None
    if origin_kind == "peer":
        return TextKind.MESSAGE
    if entry.get("isMeta") is True or origin_kind not in (None, "human"):
        return None
    return TextKind.OWNER


def _content_of(entry: dict) -> object:
    message = entry.get("message")
    return message.get("content") if isinstance(message, dict) else None


def _model_of(entry: dict) -> str:
    message = entry.get("message")
    model = message.get("model") if isinstance(message, dict) else None
    # Claude Code writes "<synthetic>" for a line that no model wrote, such as an error.
    if not isinstance(model, str) or model.startswith("<"):
        return ""
    return model


def _texts_of(content: object) -> list[object]:
    if isinstance(content, str):
        return [content]
    return [block.get("text") for block in _blocks_of(content) if block.get("type") == "text"]


def _blocks_of(content: object) -> list[dict]:
    if not isinstance(content, list):
        return []
    return [block for block in content if isinstance(block, dict)]


def _step_text(block: dict) -> str:
    name = block.get("name")
    tool_name = name if isinstance(name, str) and name else "tool"
    tool_input = block.get("input")
    if not isinstance(tool_input, dict):
        return tool_name
    for key in STEP_DETAIL_KEYS:
        detail = tool_input.get(key)
        if isinstance(detail, str) and detail.strip():
            return f"{tool_name}: {_one_short_line(detail)}"
    return tool_name


def _one_short_line(text: str) -> str:
    return " ".join(text.split())[:STEP_DETAIL_LENGTH]


def _local_time_of(timestamp: object) -> datetime | None:
    if not isinstance(timestamp, str):
        return None
    try:
        moment = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    return moment.astimezone()

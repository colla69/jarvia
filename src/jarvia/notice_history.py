"""The last notices that Jarvia said, read back from `notices.log`."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# The time at the start of each line, as `SeveralSources._add_to_log` in `notices.py` writes it.
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_TIME_LENGTH = len("2000-01-01 00:00:00")


@dataclass(frozen=True)
class PastNotice:
    said_at: datetime
    text: str


def recent_notices(log_path: Path, count: int) -> list[PastNotice]:
    """The notices of the last `count` lines of the log, the newest first.

    A line that does not start with a time is left out. Without a log, the list is empty.

    Example:
        recent_notices(helper_folder() / "notices.log", 5)
    """
    if count <= 0:
        return []
    try:
        with log_path.open(encoding="utf-8", errors="replace") as log_file:
            last_lines = deque(log_file, maxlen=count)
    except FileNotFoundError:
        return []
    notices = [notice for line in last_lines if (notice := _notice_of(line)) is not None]
    return list(reversed(notices))


def _notice_of(line: str) -> PastNotice | None:
    if line[_TIME_LENGTH : _TIME_LENGTH + 1] != " ":
        return None
    try:
        said_at = datetime.strptime(line[:_TIME_LENGTH], _TIME_FORMAT)
    except ValueError:
        return None
    text = line[_TIME_LENGTH + 1 :].rstrip("\n")
    return PastNotice(said_at, text)

"""Remembers which action waits for a yes of the owner, and what the owner said last.

The guard runs as a new process for each tool call, so both stand in files. They are in a
folder that the guard never lets the helper touch: otherwise the helper could say yes itself.
"""

import json
import os
import time
import unicodedata
from collections.abc import Callable
from pathlib import Path

STATE_FOLDER_NAME = ".jarvia"
LONGEST_WAIT_SECONDS = 5 * 60
LONGEST_LOGGED_ACTION = 300

_PENDING_NAME = "pending.json"
_LAST_UTTERANCE_NAME = "last-utterance.json"
_LOG_NAME = "refused.log"

_YES_BEGINNINGS = tuple(
    tuple(phrase.split())
    for phrase in [
        "yes",
        "yeah",
        "yep",
        "do it",
        "go ahead",
        "go on",
        "ok",
        "okay",
        "sure",
        "please do",
        "confirmed",
        "ja",
        "mach",
        "sì",
        "si",
        "vai",
    ]
)
_WORDS_OF_A_NO = frozenset({"no", "not", "dont", "stop", "wait", "nein", "nicht", "non"})
_APOSTROPHES = str.maketrans("", "", "'’‘`")

Clock = Callable[[], float]


def is_yes(utterance: str) -> bool:
    text = unicodedata.normalize("NFC", utterance).lower().translate(_APOSTROPHES)
    words = "".join(character if character.isalnum() else " " for character in text).split()
    if not _WORDS_OF_A_NO.isdisjoint(words):
        return False
    return any(tuple(words[: len(beginning)]) == beginning for beginning in _YES_BEGINNINGS)


def create_state_folder(helper_folder: Path) -> Path:
    """Create the folder if it is missing. A missing helper folder is an error."""
    folder = helper_folder / STATE_FOLDER_NAME
    folder.mkdir(mode=0o700, exist_ok=True)
    ignore_file = folder / ".gitignore"
    if not ignore_file.exists():
        # The `.gitignore` of an older helper does not name this folder, and what the owner
        # said must not end up in a commit.
        ignore_file.write_text("*\n", encoding="utf-8")
    return folder


def record_utterance(helper_folder: Path, utterance: str, clock: Clock = time.time) -> None:
    path = create_state_folder(helper_folder) / _LAST_UTTERANCE_NAME
    # If writing fails, an older yes must not stay behind as the last word of the owner.
    path.unlink(missing_ok=True)
    _write_json(path, {"text": utterance, "time": clock()})


class Confirmations:
    """The actions that need a yes, for one helper folder."""

    def __init__(self, helper_folder: Path, clock: Clock = time.time) -> None:
        self._helper_folder = helper_folder
        self._clock = clock

    def has_yes_for(self, action: dict) -> bool:
        """Say whether the owner said yes to exactly this action, after it was refused."""
        folder = self._helper_folder / STATE_FOLDER_NAME
        pending = _read_json(folder / _PENDING_NAME)
        utterance = _read_json(folder / _LAST_UTTERANCE_NAME)
        if pending is None or utterance is None:
            return False
        try:
            return (
                pending["action"] == action
                and utterance["time"] > pending["time"]
                and 0 <= self._clock() - pending["time"] <= LONGEST_WAIT_SECONDS
                and is_yes(utterance["text"])
            )
        except (KeyError, TypeError, AttributeError):
            return False

    def use_up_yes(self) -> None:
        """Forget the waiting action, so one yes allows one call.

        This raises an error when another call has used the yes at the same moment.
        """
        (self._helper_folder / STATE_FOLDER_NAME / _PENDING_NAME).unlink()

    def wait_for_yes(self, action: dict) -> None:
        """Keep this action, in place of any other one, until the owner has answered."""
        folder = create_state_folder(self._helper_folder)
        _write_json(folder / _PENDING_NAME, {"action": action, "time": self._clock()})

    def log(self, answer: str, tool_name: str, action_text: str) -> None:
        moment = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._clock()))
        one_line = " ".join(action_text.split())[:LONGEST_LOGGED_ACTION]
        log_path = create_state_folder(self._helper_folder) / _LOG_NAME
        with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
            log_file.write(f"{moment} {answer} {tool_name} {one_line}\n")


def _read_json(path: Path) -> dict | None:
    """The content, or None if the file is missing or broken: then there is no yes."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return content if isinstance(content, dict) else None


def _write_json(path: Path, content: dict) -> None:
    # The guard may read at the same moment, and it must never see half a file.
    temporary_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary_path.write_text(json.dumps(content), encoding="utf-8")
    temporary_path.replace(path)

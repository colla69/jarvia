"""Writes down each action that the guard refused, in the private folder of the helper."""

import time
from collections.abc import Callable
from pathlib import Path

STATE_FOLDER_NAME = ".jarvia"
LONGEST_LOGGED_ACTION = 300

_LOG_NAME = "refused.log"

Clock = Callable[[], float]


def create_state_folder(helper_folder: Path) -> Path:
    """Create the folder if it is missing. A missing helper folder is an error."""
    folder = helper_folder / STATE_FOLDER_NAME
    folder.mkdir(mode=0o700, exist_ok=True)
    ignore_file = folder / ".gitignore"
    if not ignore_file.exists():
        # The `.gitignore` of an older helper does not name this folder, and the log of the
        # refused actions must not end up in a commit.
        ignore_file.write_text("*\n", encoding="utf-8")
    return folder


def add_refusal(
    helper_folder: Path, rule: str, action_text: str, clock: Clock = time.time
) -> None:
    """Add one line with the time, the rule and the action to `.jarvia/refused.log`."""
    moment = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(clock()))
    one_line = " ".join(action_text.split())[:LONGEST_LOGGED_ACTION]
    log_path = create_state_folder(helper_folder) / _LOG_NAME
    with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
        log_file.write(f"{moment} {rule} {one_line}\n")

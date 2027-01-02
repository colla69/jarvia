"""What `jarvia browser` and `jarvia app` share: the saved list of items, its lines and the
checks before typing into a field.

    saved = SavedItems("app-items.json", AppItem, "jarvia app read", "Read the window again.")
    saved.save(items)
    print_items(items, ["apply"], lambda item: f"{item.number} {item.role}: {item.name}")
    item = saved.item(3)
    focus_field(item, apps.focus, "The program is not in front.")
"""

import json
import os
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from jarvia.browser_control import PASSWORD_ROLE, matching_items
from jarvia.screen_stop import picture_folder

MOST_LINES = 150
PRIVATE_FILE_MODE = 0o600
PASSWORD_REFUSAL = "Jarvia types no password. The owner types it."


class ItemError(Exception):
    """Why a saved item cannot be used, in one sentence for the owner."""


class SavedItems:
    """The items of the last listing, kept in the picture folder for the numbers of the next
    action, readable only by the owner."""

    def __init__(self, file_name: str, item_type: type, how_to_read: str, read_again: str) -> None:
        self._file_name = file_name
        self._item_type = item_type
        self._how_to_read = how_to_read
        self._read_again = read_again

    def save(self, items: list) -> None:
        path = picture_folder() / self._file_name
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE_MODE)
        os.fchmod(descriptor, PRIVATE_FILE_MODE)
        with os.fdopen(descriptor, "w") as file:
            json.dump([asdict(item) for item in items], file)

    def item(self, number: int) -> Any:
        path = picture_folder() / self._file_name
        if not path.exists():
            raise ItemError(f"There is no list yet. Run {self._how_to_read} first.")
        for saved in json.loads(path.read_text()):
            if saved["number"] == number:
                return self._item_type(**{**saved, "path": tuple(saved["path"])})
        raise ItemError(f"There is no item {number}. {self._read_again}")


def print_items(items: list, words: list[str], line_of: Callable[[Any], str]) -> None:
    """Print one line for each item whose name holds all the words, at most `MOST_LINES`."""
    shown = matching_items(items, words)
    for item in shown[:MOST_LINES]:
        print(line_of(item))
    left_out = len(shown) - MOST_LINES
    if left_out > 0:
        print(f"... and {left_out} more; add words to narrow it")


def focus_field(item: Any, focus: Callable[[Any], bool], not_in_front_message: str) -> None:
    """Put the keyboard on the field, unless it is a password field or its window is behind."""
    if item.role == PASSWORD_ROLE:
        raise ItemError(PASSWORD_REFUSAL)
    if not focus(item):
        raise ItemError(not_in_front_message)

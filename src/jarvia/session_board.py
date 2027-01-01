"""A board of the owner's sessions, one JSON file each in a folder.

The helper session keeps the board current with `jarvia board`: which sessions exist, which
work, which wait for the owner and with what question, and which are done.
"""

import json
import logging
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from jarvia.waits import session_file_name

BOARD_FOLDER_NAME = "board"

logger = logging.getLogger(__name__)


class CardState(Enum):
    WORKING = "working"
    ASKS = "asks"
    DONE = "done"
    IDLE = "idle"


# The order of the cards on the board: what needs the owner first.
_STATE_ORDER = [CardState.ASKS, CardState.WORKING, CardState.DONE, CardState.IDLE]


@dataclass(frozen=True)
class Card:
    session_name: str
    state: CardState
    # The question for ASKS, the result in one sentence for DONE, and empty otherwise.
    text: str
    changed_at: float


def set_card(folder: Path, session_name: str, state: CardState, text: str = "") -> None:
    """Put this session on the board with this state. A card of the session is replaced.

    Example:
        set_card(helper_folder() / "board", "alpha", CardState.ASKS, "Shall I push?")
    """
    _write_card(folder, Card(session_name, state, text, time.time()))


def remove_card(folder: Path, session_name: str) -> None:
    """Take this session off the board. Without a card, do nothing."""
    _card_path(folder, session_name).unlink(missing_ok=True)


def mark_seen(folder: Path, session_names: list[str]) -> None:
    """Make the board hold exactly these sessions.

    A listed session without a card gets an IDLE card. A listed session with a card keeps it.
    A card of a session that is not listed is removed.
    """
    listed_names = set(session_names)
    existing_cards = cards(folder)
    for card in existing_cards:
        if card.session_name not in listed_names:
            remove_card(folder, card.session_name)
    names_with_a_card = {card.session_name for card in existing_cards}
    for session_name in session_names:
        if session_name not in names_with_a_card:
            set_card(folder, session_name, CardState.IDLE)


def cards(folder: Path) -> list[Card]:
    """The cards: ASKS first, then WORKING, DONE and IDLE; in one state the newest change first.

    A file that cannot be read is left out and logged.
    """
    if not folder.is_dir():
        return []
    found = [card for path in folder.glob("*.json") if (card := _read_card(path)) is not None]
    return sorted(
        found,
        key=lambda card: (_STATE_ORDER.index(card.state), -card.changed_at, card.session_name),
    )


def clear_board(folder: Path) -> None:
    """Take every session off the board."""
    if not folder.is_dir():
        return
    for path in folder.glob("*.json"):
        path.unlink(missing_ok=True)


def _write_card(folder: Path, card: Card) -> None:
    folder.mkdir(exist_ok=True)
    content = {
        "session": card.session_name,
        "state": card.state.value,
        "text": card.text,
        "changed_at": card.changed_at,
    }
    # Written aside and renamed, so a reader never sees half a file.
    path = _card_path(folder, card.session_name)
    unfinished_path = folder / f"{path.stem}-{uuid.uuid4().hex}.tmp"
    unfinished_path.write_text(json.dumps(content), encoding="utf-8")
    unfinished_path.rename(path)


def _read_card(path: Path) -> Card | None:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        return Card(
            str(content["session"]),
            CardState(content["state"]),
            str(content["text"]),
            float(content["changed_at"]),
        )
    except FileNotFoundError:
        # The card was removed while the folder was read.
        return None
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error("board_card_unusable: %s: %s", path.name, error)
        return None


def _card_path(folder: Path, session_name: str) -> Path:
    return folder / f"{session_file_name(session_name)}.json"

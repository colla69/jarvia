"""A board of the owner's sessions, one JSON file each in a folder.

The helper session keeps the board current with `jarvia board`: which sessions exist, which
work, which wait for the owner and with what question, and which are done. Jarvia itself also
adds and removes the sessions of this machine and follows what they do, with
`mark_local_seen`.
"""

import json
import logging
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from jarvia.sessions import same_name
from jarvia.waits import session_file_name

BOARD_FOLDER_NAME = "board"
# The sessions of this machine at the last look, one name on each line. It holds no card.
LOCAL_SESSIONS_FILE_NAME = "local-sessions.list"
# Jarvia's own sessions, the helper and the router, at the last look. They never get a card.
OWN_SESSIONS_FILE_NAME = "own-sessions.list"

logger = logging.getLogger(__name__)


class CardState(Enum):
    WORKING = "working"
    ASKS = "asks"
    DONE = "done"
    IDLE = "idle"


# The order of the cards on the board: what needs the owner first.
_STATE_ORDER = [CardState.ASKS, CardState.WORKING, CardState.DONE, CardState.IDLE]


class LocalActivity(Enum):
    """What a session of this machine does, as `claude agents --json` says."""

    BUSY = "busy"
    QUIET = "quiet"


@dataclass(frozen=True)
class LocalSession:
    name: str
    folder: str | None
    activity: LocalActivity
    # False for a background session that does not work: it gets no card.
    is_shown: bool = True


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
    """Make the board hold these sessions of every machine, as the helper lists them.

    A listed session without a card gets an IDLE card. A listed session with a card keeps it.
    A card of a session that is not listed is removed, unless the last list of this machine
    holds it: the helper may not see each session of this machine. Jarvia's own sessions get
    no card, because a click on one would connect the owner to Jarvia itself.
    """
    own_names = _names_in_list(folder / OWN_SESSIONS_FILE_NAME)
    session_names = [name for name in session_names if not _is_among(name, own_names)]
    kept_names = [*session_names, *_names_in_list(folder / LOCAL_SESSIONS_FILE_NAME)]
    existing_cards = cards(folder)
    for card in existing_cards:
        if not _is_among(card.session_name, kept_names):
            remove_card(folder, card.session_name)
    _add_idle_cards(folder, session_names, existing_cards)


def mark_local_seen(folder: Path, sessions: list[LocalSession], own_names: list[str]) -> None:
    """Make the board hold these sessions of this machine, and keep those of other machines.

    A card of one of `own_names`, Jarvia's own sessions, is removed. A listed session without a
    card gets an IDLE card. A card is removed only when the last list of this machine held it
    and this one does not. Then each listed card follows what its session does.

    Example:
        mark_local_seen(board, [LocalSession("alpha", "/code/alpha", LocalActivity.BUSY)], [])
    """
    session_names = [session.name for session in sessions]
    _write_name_list(folder / OWN_SESSIONS_FILE_NAME, own_names)
    last_local_names = _names_in_list(folder / LOCAL_SESSIONS_FILE_NAME)
    existing_cards = cards(folder)
    for card in existing_cards:
        is_own = _is_among(card.session_name, own_names)
        closed_here = _is_among(card.session_name, last_local_names) and not _is_among(
            card.session_name, session_names
        )
        if is_own or closed_here:
            remove_card(folder, card.session_name)
    _add_idle_cards(folder, session_names, existing_cards)
    _follow_activities(folder, sessions)
    _write_name_list(folder / LOCAL_SESSIONS_FILE_NAME, session_names)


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
    (folder / LOCAL_SESSIONS_FILE_NAME).unlink(missing_ok=True)
    (folder / OWN_SESSIONS_FILE_NAME).unlink(missing_ok=True)


def _add_idle_cards(folder: Path, session_names: list[str], existing_cards: list[Card]) -> None:
    names_with_a_card = [card.session_name for card in existing_cards]
    for session_name in session_names:
        if not _is_among(session_name, names_with_a_card):
            set_card(folder, session_name, CardState.IDLE)
            names_with_a_card.append(session_name)


def _follow_activities(folder: Path, sessions: list[LocalSession]) -> None:
    current_cards = cards(folder)
    for session in sessions:
        card = next(
            (card for card in current_cards if same_name(card.session_name, session.name)), None
        )
        if card is None:
            continue
        new_state = _state_for_activity(session.activity, card)
        if new_state is not None:
            set_card(folder, card.session_name, new_state)


def _state_for_activity(activity: LocalActivity, card: Card) -> CardState | None:
    """The new state of a card, with no text, or None when the card stays as it is.

    A question or a result that the helper wrote stays until the session works again. Jarvia
    itself never sets ASKS. An ASKS card without a text, which an older Jarvia or
    `jarvia board set NAME asks` made, turns IDLE when the session is quiet.
    """
    if activity is LocalActivity.BUSY and card.state is not CardState.WORKING:
        return CardState.WORKING
    if activity is LocalActivity.QUIET and card.state is CardState.WORKING:
        return CardState.IDLE
    if activity is LocalActivity.QUIET and card.state is CardState.ASKS and card.text == "":
        return CardState.IDLE
    return None


def _is_among(session_name: str, session_names: list[str]) -> bool:
    return any(same_name(name, session_name) for name in session_names)


def _names_in_list(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    return [line for line in text.splitlines() if line]


def _write_name_list(path: Path, names: list[str]) -> None:
    _write_aside_and_rename(path, "".join(f"{name}\n" for name in names))


def _write_card(folder: Path, card: Card) -> None:
    content = {
        "session": card.session_name,
        "state": card.state.value,
        "text": card.text,
        "changed_at": card.changed_at,
    }
    _write_aside_and_rename(_card_path(folder, card.session_name), json.dumps(content))


def _write_aside_and_rename(path: Path, content: str) -> None:
    # Written aside and renamed, so a reader never sees half a file.
    path.parent.mkdir(exist_ok=True)
    unfinished_path = path.parent / f"{path.stem}-{uuid.uuid4().hex}.tmp"
    unfinished_path.write_text(content, encoding="utf-8")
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

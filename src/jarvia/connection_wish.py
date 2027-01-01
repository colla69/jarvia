"""The helper session's wish to connect the owner to a session, or to go back, as a file.

`jarvia connect` writes the wish into the helper folder. The running Jarvia takes it there.
"""

import json
import logging
import threading
import uuid
from pathlib import Path

from jarvia.connection import Connection
from jarvia.session_board import BOARD_FOLDER_NAME, cards

CONNECTION_WISH_NAME = "connection.json"
LOOK_EVERY_SECONDS = 1.0

logger = logging.getLogger(__name__)


def wish_connection(helper_folder: Path, session_name: str) -> None:
    """Ask the running Jarvia to connect the owner to this session.

    Example:
        wish_connection(helper_folder(), "alpha")
    """
    _write_wish(helper_folder, {"session": session_name})


def wish_back(helper_folder: Path) -> None:
    """Ask the running Jarvia to end the connection."""
    _write_wish(helper_folder, {"session": None})


class ConnectionWishes:
    """Looks once a second for a wish, and for a connected session that left the board.

    Example:
        wishes = ConnectionWishes(helper_folder(), connection)
        wishes.start()
        ...
        wishes.stop()
    """

    def __init__(self, helper_folder: Path, connection: Connection) -> None:
        self._wish_path = helper_folder / CONNECTION_WISH_NAME
        self._board_folder = helper_folder / BOARD_FOLDER_NAME
        self._connection = connection
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._look_until_stopped, daemon=True)

    def start(self) -> None:
        # A wish from before the start belongs to a connection that did not survive it.
        self._wish_path.unlink(missing_ok=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()
        self._thread.join()

    def look_once(self) -> None:
        """Take a wish if there is one, then go back if the connected session has no card."""
        try:
            self._take_wish()
            self._go_back_when_the_session_is_gone()
        except OSError:
            # The next look tries again.
            logger.exception("connection_wish_failed")

    def _look_until_stopped(self) -> None:
        while not self._stopped.wait(LOOK_EVERY_SECONDS):
            self.look_once()

    def _take_wish(self) -> None:
        # Moved to a name of its own before reading, so a wish written meanwhile stays.
        taken_path = self._wish_path.with_name(f"connection-taken-{uuid.uuid4().hex}.tmp")
        try:
            self._wish_path.rename(taken_path)
        except FileNotFoundError:
            return
        try:
            text = taken_path.read_text(encoding="utf-8")
        finally:
            taken_path.unlink(missing_ok=True)
        try:
            session_name = json.loads(text)["session"]
        except (ValueError, KeyError, TypeError) as error:
            logger.error("connection_wish_unusable: %s", error)
            return
        if session_name is None:
            self._connection.back()
        else:
            self._connection.connect(str(session_name))

    def _go_back_when_the_session_is_gone(self) -> None:
        session_name = self._connection.connected_to
        if session_name is None:
            return
        if not has_card(self._board_folder, session_name):
            self._connection.back()


def has_card(board_folder: Path, session_name: str) -> bool:
    return any(card.session_name == session_name for card in cards(board_folder))


def _write_wish(helper_folder: Path, content: dict) -> None:
    # Written aside and renamed, so Jarvia never reads half a file.
    path = helper_folder / CONNECTION_WISH_NAME
    unfinished_path = helper_folder / f"connection-{uuid.uuid4().hex}.tmp"
    unfinished_path.write_text(json.dumps(content), encoding="utf-8")
    unfinished_path.rename(path)

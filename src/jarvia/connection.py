"""The owner's connection to one session: while it lasts, each line goes to that session."""

import re
import threading
from collections.abc import Callable, Iterator

from jarvia.ports import Brain

# Gets the new session name, or None, and whether the owner made the change in the window.
ConnectionCallback = Callable[[str | None, bool], None]


class Connection:
    """Which session the owner is connected to, if any. Safe to use from several threads.

    Each callback gets the new session name, or None after going back, and whether the owner
    made the change in the window. It runs in the thread that made the change.

    Example:
        connection = Connection()
        connection.on_changed(print)
        connection.connect("alpha")  # prints "alpha False"
        connection.back(said_by_owner_in_window=True)  # prints "None True"
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._connected_to: str | None = None
        self._next_line_is_for_jarvia = False
        self._callbacks: list[ConnectionCallback] = []

    @property
    def connected_to(self) -> str | None:
        with self._lock:
            return self._connected_to

    def on_changed(self, callback: ConnectionCallback) -> None:
        with self._lock:
            self._callbacks.append(callback)

    def connect(self, session_name: str, *, said_by_owner_in_window: bool = False) -> None:
        """Connect to this session. Connecting to the session already connected does nothing."""
        self._change_to(session_name, said_by_owner_in_window)

    def back(self, *, said_by_owner_in_window: bool = False) -> None:
        """Go back to Jarvia. Without a connection, do nothing."""
        self._change_to(None, said_by_owner_in_window)

    def next_line_is_for_jarvia(self) -> None:
        """Let the next line go to Jarvia itself, once. The connection stays."""
        with self._lock:
            self._next_line_is_for_jarvia = True

    def take_line_for_jarvia(self) -> bool:
        """Whether this line goes to Jarvia itself. Only the first call after the wish says so."""
        with self._lock:
            is_for_jarvia, self._next_line_is_for_jarvia = self._next_line_is_for_jarvia, False
            return is_for_jarvia

    def _change_to(self, session_name: str | None, said_by_owner_in_window: bool) -> None:
        with self._lock:
            if session_name == self._connected_to:
                return
            self._connected_to = session_name
            callbacks = list(self._callbacks)
        # Outside the lock, so a callback may read `connected_to`.
        for callback in callbacks:
            callback(session_name, said_by_owner_in_window)


ANSWER_LINE_START = "Answer for "


def answer_line(session_name: str, answer: str) -> str:
    """The line that answers the question of a session, such as `Answer for alpha: yes`."""
    return f"{ANSWER_LINE_START}{session_name}: {answer}"


_FORWARDED_LINE = re.compile(r"\[to session (?P<session>[^\]]+)\] (?P<line>.*)", re.DOTALL)


def forwarded_line(session_name: str, line: str) -> str:
    """The request that asks the helper to pass `line` on to the session."""
    return f"[to session {session_name}] {line}"


def split_forwarded_line(request: str) -> tuple[str | None, str]:
    """The session that a request from `forwarded_line` goes to, and the owner's line in it.

    Any other request gives None and the request itself.

    Example:
        split_forwarded_line("[to session alpha] Run the tests.")  # ("alpha", "Run the tests.")
    """
    match = _FORWARDED_LINE.fullmatch(request)
    if match is None:
        return None, request
    return match["session"], match["line"]


def is_for_the_connection(text: str) -> bool:
    """Whether a line goes to the connected session. An answer goes to the session it names."""
    return not text.startswith(ANSWER_LINE_START)


class ConnectedBrain:
    """Asks the brain to pass each line on to the connected session, and else asks it directly.

    An answer to the question of a session, such as `Answer for beta: yes`, always goes to the
    brain directly, so it reaches the session that asked. So does the one line after
    `Connection.next_line_is_for_jarvia`.

    Example:
        brain = ConnectedBrain(claude_brain, connection)
        connection.connect("alpha")
        brain.ask("Run the tests.")  # asks "[to session alpha] Run the tests."
    """

    def __init__(self, brain: Brain, connection: Connection) -> None:
        self._brain = brain
        self._connection = connection

    def ask(self, text: str) -> Iterator[str]:
        session_name = self._connection.connected_to
        is_for_jarvia = self._connection.take_line_for_jarvia()
        if session_name is None or is_for_jarvia or not is_for_the_connection(text):
            yield from self._brain.ask(text)
        else:
            yield from self._brain.ask(forwarded_line(session_name, text))

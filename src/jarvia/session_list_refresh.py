"""Asks the helper for the sessions of every machine now and then, so the board stays current.

Only the helper sees the sessions of other machines, through its `ListAgents` tool.
"""

import logging
import threading
from collections.abc import Callable

from jarvia.one_at_a_time_brain import OneAtATimeBrain

SESSION_LIST_REQUEST = (
    "Refresh the board: call ListAgents and run jarvia board seen. Answer with the one word done."
)
# How long a round waits when the owner's answer runs, or while the window is hidden.
RETRY_SECONDS = 15
# How often the wait for the opening looks whether it must stop.
_OPENING_LOOK_SECONDS = 1
# Short, because a running refresh can hold a whole helper turn, and nothing ends it. The thread
# dies with Jarvia, and an error of the closed brain is only logged.
_STOP_TIMEOUT_SECONDS = 1

logger = logging.getLogger(__name__)


class SessionListRefresh:
    """Asks the helper once at the start, and then every `every_seconds` while it is wanted.

    The first round runs even when `is_wanted` says no. A round in which the owner's answer
    runs is tried again after `retry_seconds`. With `after_opening`, the first round waits
    until the brain has answered the opening.

    Example:
        refresh = SessionListRefresh(brain, 300, window.isVisible, after_opening=False)
        refresh.start()
        refresh.stop()
    """

    def __init__(
        self,
        brain: OneAtATimeBrain,
        every_seconds: float,
        is_wanted: Callable[[], bool],
        *,
        after_opening: bool,
        retry_seconds: float = RETRY_SECONDS,
    ) -> None:
        self._brain = brain
        self._every_seconds = every_seconds
        self._is_wanted = is_wanted
        self._after_opening = after_opening
        self._retry_seconds = retry_seconds
        self._must_stop = threading.Event()
        self._thread = threading.Thread(
            target=self._refresh, name="session-list-refresh", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def _refresh(self) -> None:
        if self._after_opening and not self._waited_for_opening():
            return
        self._ask_until_asked()
        while not self._must_stop.wait(self._every_seconds):
            if self._waited_until_wanted():
                self._ask_until_asked()

    def _waited_for_opening(self) -> bool:
        """Whether the opening was answered. False when the refresh must stop first."""
        while not self._brain.wait_for_first_answer(_OPENING_LOOK_SECONDS):
            if self._must_stop.is_set():
                return False
        return True

    def _waited_until_wanted(self) -> bool:
        """Whether a round is wanted now. False when the refresh must stop first."""
        while not self._is_wanted():
            if self._must_stop.wait(self._retry_seconds):
                return False
        return True

    def _ask_until_asked(self) -> None:
        while not self._must_stop.is_set():
            if self._ask_once():
                return
            self._must_stop.wait(self._retry_seconds)

    def _ask_once(self) -> bool:
        try:
            return self._brain.ask_quietly(SESSION_LIST_REQUEST)
        except Exception:
            # The board only stays older. The owner hears nothing of it.
            logger.exception("session_list_not_refreshed")
            return True

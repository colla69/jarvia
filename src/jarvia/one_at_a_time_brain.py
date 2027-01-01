"""A brain that answers one question at a time, for the owner and for Jarvia's own questions."""

import threading
from collections.abc import Iterator

from jarvia.ports import Brain, NoticeSource


class OneAtATimeBrain:
    """Passes each question on, and never lets two threads ask the brain at once.

    `ask` waits until no other question runs. `ask_quietly` asks only when no other question
    runs, and never waits.

    Example:
        brain = OneAtATimeBrain(create_brain(config, None))
        if not brain.ask_quietly("Refresh the board."):
            ...  # Try again later: an answer runs.
    """

    def __init__(self, brain: Brain) -> None:
        self._brain = brain
        self._asking = threading.Lock()
        self._answered_once = threading.Event()
        # Set only when the brain has it, so the announcer still sees whether it has notices.
        if isinstance(brain, NoticeSource):
            self.next_notice = brain.next_notice

    def ask(self, text: str) -> Iterator[str]:
        """Yield the answer. The lock holds from the first piece to the last."""
        try:
            with self._asking:
                yield from self._brain.ask(text)
        finally:
            self._answered_once.set()

    def ask_quietly(self, text: str) -> bool:
        """Ask and throw the answer away, and return True; return False at once if busy."""
        if not self._asking.acquire(blocking=False):
            return False
        try:
            for _piece in self._brain.ask(text):
                pass
        finally:
            self._asking.release()
        return True

    def wait_for_first_answer(self, timeout: float) -> bool:
        """Whether an answer of `ask` has ended, waiting up to `timeout` seconds for one."""
        return self._answered_once.wait(timeout)

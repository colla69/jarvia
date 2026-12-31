"""Commands that Jarvia obeys at once, without asking the brain."""

from typing import Protocol


class Reflex(Protocol):
    def handle(self, utterance: str) -> bool:
        """Obey the utterance and return True, or return False to leave it to the brain.

        This runs before every question to the brain, so it must return quickly.
        """
        ...

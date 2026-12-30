"""Decides whether something Jarvia heard was meant for it."""

import re
import time
from collections.abc import Callable, Sequence

# Speech recognition mishears the name, so several spellings count.
DEFAULT_NAMES = ("jarvia", "jarvis", "java")
DEFAULT_WINDOW_SECONDS = 20.0

_GAP = r"""[\s.,;:!?…'"“”‘’()\-–—]*"""
_GREETING = rf"(?:(?:hey|okay|ok)\b{_GAP})?"
# "Jarvia's tests" talks about Jarvia, not to it, so the name may not go on after an apostrophe.
_NAME_ENDS = r"(?!['’]?\w)"


class Attention:
    """Jarvia is addressed by name, and for a short time after its own answer without it."""

    def __init__(
        self,
        names: Sequence[str],
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not names or not all(name.strip() for name in names):
            raise ValueError("Attention needs at least one name, and no name may be empty")
        self._call_patterns = _call_patterns(names)
        self._window_seconds = window_seconds
        self._clock = clock
        self._answered_at: float | None = None

    def meant_for_me(self, utterance: str) -> str | None:
        """Return the text to act on, or None when the utterance is not for Jarvia.

        The text is empty when the utterance was only the name.
        """
        if self._is_follow_up_time():
            return utterance
        for pattern in self._call_patterns:
            if call := pattern.search(utterance):
                text_around_call = (utterance[: call.start()], utterance[call.end() :])
                return " ".join(text for text in text_around_call if text)
        return None

    def answered(self) -> None:
        """Record that Jarvia has just finished speaking."""
        self._answered_at = self._clock()

    def _is_follow_up_time(self) -> bool:
        if self._answered_at is None:
            return False
        return self._clock() - self._answered_at < self._window_seconds


def _call_patterns(names: Sequence[str]) -> list[re.Pattern[str]]:
    """Return the patterns that find the call to Jarvia, in the order to try them.

    A name can also be an ordinary word of the request, such as "java". The call is most
    likely the name after a comma at the end, then the one at the start, then the one at the
    end. So "Java tests are failing, Jarvia" keeps the word "Java".
    """
    longest_first = sorted((name.strip() for name in names), key=len, reverse=True)
    any_name = "|".join(re.escape(name) for name in longest_first)
    # A call can repeat the name, as in "Jarvia! Jarvia!".
    call = (
        rf"(?<!\w)(?P<name>{any_name}){_NAME_ENDS}"
        rf"(?:{_GAP}{_GREETING}(?P=name){_NAME_ENDS})*"
    )
    return [
        re.compile(pattern, re.IGNORECASE)
        for pattern in (
            rf"\A{_GAP}(?:{_GREETING}(?<!\w)(?:{any_name}){_NAME_ENDS}{_GAP})+\Z",
            rf"{_GAP},\s*{call}{_GAP}\Z",
            rf"\A{_GAP}{_GREETING}{call}{_GAP}",
            rf"{_GAP}{call}{_GAP}\Z",
            rf"{_GAP}{call}{_GAP}",
        )
    ]

"""Standard lines with several wordings, so Jarvia does not sound like a machine."""

import random
from collections.abc import Callable, Sequence

# Each wording holds `{address}`, such as "sir".
ACKNOWLEDGEMENTS = (
    "One moment, {address}.",
    "Give me a second, {address}.",
    "Working on it, {address}.",
    "Bear with me, {address}.",
)

# The last wording that each list gave, with the list as a tuple for the key.
_last_picks: dict[tuple[str, ...], str] = {}


def varied(wordings: Sequence[str], choose: Callable[[Sequence[str]], str] = random.choice) -> str:
    """One of the wordings, never the one this list gave last time.

    Example:
        speaker.say(varied(("I am back.", "Back again.")))
    """
    if not wordings:
        raise ValueError("A list of wordings needs at least one wording.")
    key = tuple(wordings)
    last_pick = _last_picks.get(key)
    candidates = [wording for wording in wordings if wording != last_pick] or list(wordings)
    pick = choose(candidates)
    _last_picks[key] = pick
    return pick

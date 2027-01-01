"""The small line under a session name in the window, as plain text."""

from jarvia.session_board import Card, CardState

SECONDS_PER_MINUTE = 60


def small_line(card: Card, now: float) -> str:
    """The line under the session name: what the session does, and for how long it works.

    Example:
        small_line(Card("alpha", CardState.WORKING, "", changed_at), time.time())
        # "working, 4 min"
    """
    if card.state == CardState.WORKING:
        return f"working, {_minutes_since(card.changed_at, now)}"
    if card.state == CardState.ASKS:
        return "needs your answer"
    if card.state == CardState.DONE:
        return "done"
    return ""


def _minutes_since(changed_at: float, now: float) -> str:
    minutes = int(max(0.0, now - changed_at) // SECONDS_PER_MINUTE)
    if minutes < 1:
        return "less than 1 min"
    return f"{minutes} min"

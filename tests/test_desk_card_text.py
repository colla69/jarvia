import pytest

from jarvia.desk.card_text import small_line
from jarvia.session_board import Card, CardState

NOW = 1_000_000.0


def card_in(state: CardState, seconds_ago: float = 0.0) -> Card:
    return Card("alpha", state, "Delete the old copies?", NOW - seconds_ago)


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (CardState.ASKS, "needs your answer"),
        (CardState.DONE, "done"),
        (CardState.IDLE, ""),
    ],
)
def test_each_state_has_its_line(state, expected):
    assert small_line(card_in(state, seconds_ago=600), NOW) == expected


def test_a_working_session_shows_its_whole_minutes():
    working = card_in(CardState.WORKING, seconds_ago=4 * 60 + 59)

    assert small_line(working, NOW) == "working, 4 min"


def test_a_working_session_below_one_minute_says_less_than_one():
    working = card_in(CardState.WORKING, seconds_ago=59)

    assert small_line(working, NOW) == "working, less than 1 min"


def test_a_change_in_the_future_counts_as_now():
    working = card_in(CardState.WORKING, seconds_ago=-30)

    assert small_line(working, NOW) == "working, less than 1 min"

import time
from datetime import datetime

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from jarvia.desk.happened_feed import HappenedFeed  # noqa: E402
from jarvia.desk.session_cards import NO_SESSIONS_LINE, SessionCards  # noqa: E402
from jarvia.notice_history import PastNotice  # noqa: E402
from jarvia.session_board import Card, CardState  # noqa: E402


@pytest.fixture(scope="module")
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def card(name: str, state: CardState, text: str = "") -> Card:
    return Card(name, state, text, time.time())


def test_the_cards_appear_in_the_order_given(application):
    column = SessionCards()

    column.show_cards([card("beta", CardState.ASKS), card("alpha", CardState.WORKING)])

    assert column.shown_card_names == ["beta", "alpha"]
    assert not column.shows_empty_line


def test_a_click_on_a_card_sends_its_name(application):
    column = SessionCards()
    column.show_cards([card("alpha", CardState.IDLE), card("beta", CardState.DONE)])
    column.show()
    chosen = []
    column.session_chosen.connect(chosen.append)

    second_card = column.findChildren(QtWidgets.QFrame, "sessionCard")[1]
    QTest.mouseClick(second_card, Qt.MouseButton.LeftButton)

    assert chosen == ["beta"]


def test_without_cards_the_column_says_so(application):
    column = SessionCards()
    column.show_cards([card("alpha", CardState.IDLE)])

    column.show_cards([])

    assert column.shown_card_names == []
    assert column.shows_empty_line
    assert NO_SESSIONS_LINE == "No sessions yet."


def test_a_session_name_shows_as_plain_text(application):
    column = SessionCards()

    column.show_cards([card("<b>alpha</b>", CardState.IDLE)])

    name_label = column.findChild(QtWidgets.QLabel, "cardName")
    assert name_label.textFormat() == Qt.TextFormat.PlainText


def test_the_notices_appear_as_given_with_their_time(application):
    feed = HappenedFeed()

    feed.show_notices(
        [
            PastNotice(datetime(2030, 5, 1, 14, 7), "alpha is done."),
            PastNotice(datetime(2030, 5, 1, 9, 30), "beta waits."),
        ]
    )

    assert feed.shown_notice_lines == ["14:07 alpha is done.", "09:30 beta waits."]


def test_a_question_shows_both_answers(application):
    feed = HappenedFeed()

    feed.show_question(card("alpha", CardState.ASKS, "Delete the old copies?"))

    assert feed.shows_question
    shown_texts = [label.text() for label in feed.findChildren(QtWidgets.QLabel)]
    assert "alpha asks:" in shown_texts
    assert "Delete the old copies?" in shown_texts
    assert feed.answer_button("yes").isVisibleTo(feed)
    assert feed.answer_button("no").isVisibleTo(feed)


def test_a_click_on_an_answer_sends_the_session_and_the_answer(application):
    feed = HappenedFeed()
    feed.show_question(card("alpha", CardState.ASKS, "Delete the old copies?"))
    feed.show()
    answers = []
    feed.answered.connect(lambda name, answer: answers.append((name, answer)))

    QTest.mouseClick(feed.answer_button("no"), Qt.MouseButton.LeftButton)

    assert answers == [("alpha", "no")]


def test_without_a_question_the_answers_are_hidden(application):
    feed = HappenedFeed()
    feed.show_question(card("alpha", CardState.ASKS, "Delete the old copies?"))

    feed.show_question(None)

    assert not feed.shows_question

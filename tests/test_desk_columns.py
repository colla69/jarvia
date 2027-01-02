import time
from datetime import datetime

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from jarvia.desk.chat_view import ChatLine, ChatSide, ChatView  # noqa: E402
from jarvia.desk.happened_feed import (  # noqa: E402
    DELETE_BUTTON_TIP,
    DELETE_QUESTION,
    HappenedFeed,
)
from jarvia.desk.session_cards import (  # noqa: E402
    COLUMN_WIDTH,
    DELETE_SESSION_QUESTION,
    DELETE_SESSION_TIP,
    NO_SESSIONS_LINE,
    SessionCards,
)
from jarvia.session_board import Card, CardState  # noqa: E402
from jarvia.threads import LineAuthor, Thread, ThreadLine  # noqa: E402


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


def test_the_same_cards_again_build_no_card(application):
    column = SessionCards()
    cards = [card("beta", CardState.ASKS), card("alpha", CardState.WORKING)]
    column.show_cards(cards)
    button_before = column.delete_button("alpha")

    column.show_cards(list(cards))

    assert column.delete_button("alpha") is button_before


def test_a_changed_card_builds_the_cards_anew(application):
    column = SessionCards()
    column.show_cards([card("alpha", CardState.WORKING)])
    button_before = column.delete_button("alpha")

    column.show_cards([card("alpha", CardState.DONE, "It is done.")])

    assert column.delete_button("alpha") is not button_before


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


def test_the_session_column_shows_a_note_below_the_cards(application):
    column = SessionCards()
    column.show_cards([card("alpha", CardState.IDLE), card("beta", CardState.DONE)])
    column.resize(COLUMN_WIDTH, 600)
    column.show()

    column.show_note("No sound output has a made-up name.")
    column.layout().activate()

    note = column.findChild(QtWidgets.QLabel, "note")
    last_card = column.findChildren(QtWidgets.QFrame, "sessionCard")[-1]
    assert column.shown_note == "No sound output has a made-up name."
    assert note.isVisibleTo(column)
    assert note.y() >= last_card.y() + last_card.height()
    column.close()


def test_an_empty_note_hides_the_note(application):
    column = SessionCards()
    column.show_note("A made-up note.")

    column.show_note("")

    assert column.shown_note == ""
    assert not column.findChild(QtWidgets.QLabel, "note").isVisibleTo(column)


def test_a_long_note_wraps_inside_the_column(application):
    column = SessionCards()
    column.resize(COLUMN_WIDTH, 600)
    column.show()

    column.show_note("I cannot speak, so read my answers. " * 6)
    column.layout().activate()

    note = column.findChild(QtWidgets.QLabel, "note")
    assert note.wordWrap()
    assert note.width() <= COLUMN_WIDTH
    column.close()


def test_a_session_name_shows_as_plain_text(application):
    column = SessionCards()

    column.show_cards([card("<b>alpha</b>", CardState.IDLE)])

    name_label = column.findChild(QtWidgets.QLabel, "cardName")
    assert name_label.textFormat() == Qt.TextFormat.PlainText


def notice_line(hour: int, minute: int, text: str, author=LineAuthor.NOTICE) -> ThreadLine:
    return ThreadLine(datetime(2030, 5, 1, hour, minute), author, text)


def thread(title: str, text: str = "Something happened.") -> Thread:
    return Thread(title, notice_line(14, 7, text), 1)


def test_the_feed_shows_one_row_for_each_thread(application):
    feed = HappenedFeed()

    feed.show_threads([thread("mail"), thread("session alpha"), thread("updates")])

    assert feed.shown_thread_titles == ["mail", "session alpha", "updates"]
    assert feed.open_thread_title is None


def test_the_same_threads_again_build_no_rows(application):
    feed = HappenedFeed()
    feed.show_threads([thread("mail"), thread("updates")])
    button_before = feed.delete_button("mail")

    feed.show_threads([thread("mail"), thread("updates")])

    assert feed.delete_button("mail") is button_before


def test_a_changed_thread_builds_the_rows_anew(application):
    feed = HappenedFeed()
    feed.show_threads([thread("mail"), thread("updates")])
    button_before = feed.delete_button("mail")

    feed.show_threads([thread("mail", "A new mail."), thread("updates")])

    assert feed.delete_button("mail") is not button_before


def test_the_feed_shows_at_most_eight_rows(application):
    feed = HappenedFeed()

    feed.show_threads([thread(f"topic {number}") for number in range(12)])

    assert feed.shown_thread_titles == [f"topic {number}" for number in range(8)]


def test_a_row_shows_the_title_and_the_newest_line(application):
    feed = HappenedFeed()

    feed.show_threads([thread("mail", "Two new mails.")])

    row = feed.findChild(QtWidgets.QFrame, "threadRow")
    assert row.findChild(QtWidgets.QLabel, "threadTitle").text() == "mail"
    assert row.findChild(QtWidgets.QLabel, "threadLine").text() == "14:07 Two new mails."


def test_a_click_on_a_row_sends_thread_chosen(application):
    feed = HappenedFeed()
    feed.show_threads([thread("mail"), thread("session alpha")])
    feed.show()
    chosen = []
    feed.thread_chosen.connect(chosen.append)

    second_row = feed.findChildren(QtWidgets.QFrame, "threadRow")[1]
    QTest.mouseClick(second_row, Qt.MouseButton.LeftButton)

    assert chosen == ["session alpha"]


def test_an_open_thread_shows_its_lines_with_the_author(application):
    feed = HappenedFeed()
    feed.show_threads([thread("session alpha")])

    feed.show_open_thread(
        "session alpha",
        [
            notice_line(9, 30, "alpha is done."),
            notice_line(9, 31, "What did it change?", LineAuthor.OWNER),
            notice_line(9, 31, "Two files.", LineAuthor.JARVIA),
        ],
    )

    assert feed.open_thread_title == "session alpha"
    assert feed.shown_thread_titles == []
    assert feed.shown_open_lines == [
        "09:30 alpha is done.",
        "09:31 you: What did it change?",
        "09:31 Jarvia: Two files.",
    ]
    lines_view = feed.findChild(ChatView, "openThreadLines")
    assert lines_view.shown_lines[-1].text == "Two files."


def test_an_open_thread_shows_the_owner_right_and_jarvia_and_notices_left(application):
    feed = HappenedFeed()
    feed.resize(260, 400)
    feed.show()

    feed.show_open_thread(
        "session alpha",
        [
            notice_line(9, 30, "alpha is done."),
            notice_line(9, 31, "What did it change?", LineAuthor.OWNER),
            notice_line(9, 32, "Two files.", LineAuthor.JARVIA),
        ],
    )
    QtWidgets.QApplication.processEvents()

    lines_view = feed.findChild(ChatView, "openThreadLines")
    assert lines_view.shown_lines == [
        ChatLine(ChatSide.OTHER, "", "09:30", "alpha is done."),
        ChatLine(ChatSide.OWNER, "you", "09:31", "What did it change?"),
        ChatLine(ChatSide.OTHER, "Jarvia", "09:32", "Two files."),
    ]
    sides = {}
    block = lines_view.document().begin()
    while block.isValid():
        alignment = block.blockFormat().alignment()
        sides[block.text()] = alignment & Qt.AlignmentFlag.AlignHorizontal_Mask
        block = block.next()
    assert sides["What did it change?"] == Qt.AlignmentFlag.AlignRight
    assert sides["alpha is done."] == Qt.AlignmentFlag.AlignLeft
    assert sides["Two files."] == Qt.AlignmentFlag.AlignLeft


def test_back_sends_thread_closed(application):
    feed = HappenedFeed()
    feed.show_open_thread("mail", [notice_line(9, 30, "Two new mails.")])
    feed.show()
    closed = []
    feed.thread_closed.connect(lambda: closed.append(True))

    QTest.mouseClick(feed.back_button, Qt.MouseButton.LeftButton)

    assert closed == [True]


def test_the_question_stays_on_top_while_a_thread_is_open(application):
    feed = HappenedFeed()
    feed.show_question(card("alpha", CardState.ASKS, "Delete the old copies?"))

    feed.show_open_thread("mail", [notice_line(9, 30, "Two new mails.")])

    assert feed.shows_question
    assert feed.answer_button("yes").isVisibleTo(feed)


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


def shown_feed(threads: list[Thread]) -> HappenedFeed:
    feed = HappenedFeed()
    feed.show_threads(threads)
    feed.show()
    return feed


def asks_to_delete(feed: HappenedFeed, title: str) -> bool:
    QtWidgets.QApplication.processEvents()
    return (
        feed.delete_answer_button(title, "yes").isVisibleTo(feed)
        and feed.delete_answer_button(title, "no").isVisibleTo(feed)
        and not feed.delete_button(title).isVisibleTo(feed)
    )


def test_the_delete_button_has_an_icon_no_text_and_a_tooltip(application):
    feed = shown_feed([thread("mail")])

    button = feed.delete_button("mail")

    assert button.text() == ""
    assert not button.icon().isNull()
    assert button.toolTip() == DELETE_BUTTON_TIP == "Delete this thread"
    assert button.accessibleName() == DELETE_BUTTON_TIP
    assert button.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert button.objectName() == "deleteThread"
    assert button.isVisibleTo(feed)


def test_a_click_on_the_delete_button_asks_and_deletes_nothing(application):
    feed = shown_feed([thread("mail"), thread("session alpha")])
    deleted = []
    feed.thread_deleted.connect(deleted.append)

    QTest.mouseClick(feed.delete_button("session alpha"), Qt.MouseButton.LeftButton)

    assert deleted == []
    assert feed.title_to_delete == "session alpha"
    assert asks_to_delete(feed, "session alpha")
    assert not asks_to_delete(feed, "mail")
    questions = [
        label.text()
        for label in feed.findChildren(QtWidgets.QLabel, "deleteQuestion")
        if label.isVisibleTo(feed)
    ]
    assert questions == [DELETE_QUESTION] == ["Delete?"]


def test_yes_sends_thread_deleted_with_the_title(application):
    feed = shown_feed([thread("mail"), thread("session alpha")])
    deleted = []
    feed.thread_deleted.connect(deleted.append)
    QTest.mouseClick(feed.delete_button("session alpha"), Qt.MouseButton.LeftButton)

    QTest.mouseClick(feed.delete_answer_button("session alpha", "yes"), Qt.MouseButton.LeftButton)

    assert deleted == ["session alpha"]
    assert feed.title_to_delete is None


def test_no_shows_the_delete_button_again(application):
    feed = shown_feed([thread("mail")])
    deleted = []
    feed.thread_deleted.connect(deleted.append)
    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)

    QTest.mouseClick(feed.delete_answer_button("mail", "no"), Qt.MouseButton.LeftButton)

    assert deleted == []
    assert feed.title_to_delete is None
    assert not asks_to_delete(feed, "mail")
    assert feed.delete_button("mail").isVisibleTo(feed)


def test_the_question_stays_when_the_same_threads_show_again(application):
    feed = shown_feed([thread("mail"), thread("session alpha")])
    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)

    feed.show_threads([thread("mail"), thread("session alpha")])

    assert feed.title_to_delete == "mail"
    assert asks_to_delete(feed, "mail")

    feed.show_threads([thread("session alpha")])

    assert feed.title_to_delete is None


def test_a_click_on_the_delete_button_does_not_open_the_thread(application):
    feed = shown_feed([thread("mail")])
    chosen = []
    feed.thread_chosen.connect(chosen.append)

    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)
    question = feed.findChild(QtWidgets.QLabel, "deleteQuestion")
    QTest.mouseClick(question, Qt.MouseButton.LeftButton)
    QTest.mouseClick(feed.delete_answer_button("mail", "no"), Qt.MouseButton.LeftButton)
    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)
    QTest.mouseClick(feed.delete_answer_button("mail", "yes"), Qt.MouseButton.LeftButton)

    assert chosen == []


def test_the_open_thread_has_a_delete_button_that_asks_first(application):
    feed = shown_feed([thread("mail")])
    feed.show_open_thread("mail", [notice_line(9, 30, "Two new mails.")])
    deleted = []
    feed.thread_deleted.connect(deleted.append)
    assert feed.delete_button("mail").isVisibleTo(feed)

    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)
    feed.show_open_thread("mail", [notice_line(9, 30, "Two new mails.")])

    assert deleted == []
    assert asks_to_delete(feed, "mail")

    QTest.mouseClick(feed.delete_answer_button("mail", "yes"), Qt.MouseButton.LeftButton)

    assert deleted == ["mail"]


def test_the_question_goes_when_another_thread_opens(application):
    feed = shown_feed([thread("mail"), thread("session alpha")])
    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)

    feed.show_open_thread("session alpha", [notice_line(9, 30, "done.")])

    assert feed.title_to_delete is None
    assert not asks_to_delete(feed, "session alpha")


def shown_cards(cards: list[Card]) -> SessionCards:
    column = SessionCards()
    column.show_cards(cards)
    column.show()
    return column


def card_asks_to_delete(column: SessionCards, name: str) -> bool:
    QtWidgets.QApplication.processEvents()
    questions = [
        label
        for label in column.findChildren(QtWidgets.QLabel, "deleteQuestion")
        if label.isVisibleTo(column) and label.text() == DELETE_SESSION_QUESTION
    ]
    return (
        column.name_to_delete == name
        and len(questions) == 1
        and column.delete_answer_button(name, "yes").isVisibleTo(column)
        and column.delete_answer_button(name, "no").isVisibleTo(column)
    )


def shown_card_lines(column: SessionCards) -> list[str]:
    QtWidgets.QApplication.processEvents()
    return [
        label.text()
        for label in column.findChildren(QtWidgets.QLabel, "cardLine")
        if label.isVisibleTo(column)
    ]


def test_the_delete_button_of_a_card_has_an_icon_and_a_tooltip(application):
    column = shown_cards([card("alpha", CardState.IDLE)])

    button = column.delete_button("alpha")

    assert button.text() == ""
    assert not button.icon().isNull()
    assert button.toolTip() == DELETE_SESSION_TIP == "Stop and delete this session"
    assert button.accessibleName() == DELETE_SESSION_TIP
    assert button.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert button.objectName() == "deleteThread"
    assert button.isVisibleTo(column)


def test_a_click_on_the_delete_button_of_a_card_asks_and_sends_nothing(application):
    column = shown_cards([card("alpha", CardState.IDLE), card("beta", CardState.IDLE)])
    deleted = []
    column.session_deleted.connect(deleted.append)

    QTest.mouseClick(column.delete_button("beta"), Qt.MouseButton.LeftButton)

    assert deleted == []
    assert DELETE_SESSION_QUESTION == "Stop and delete?"
    assert card_asks_to_delete(column, "beta")
    assert not card_asks_to_delete(column, "alpha")


def test_yes_sends_session_deleted_with_the_name(application):
    column = shown_cards([card("alpha", CardState.IDLE), card("beta", CardState.IDLE)])
    deleted = []
    column.session_deleted.connect(deleted.append)
    QTest.mouseClick(column.delete_button("beta"), Qt.MouseButton.LeftButton)

    QTest.mouseClick(column.delete_answer_button("beta", "yes"), Qt.MouseButton.LeftButton)

    assert deleted == ["beta"]
    assert column.name_to_delete is None


def test_no_shows_the_card_as_before(application):
    column = shown_cards([card("alpha", CardState.ASKS, "Delete the old copies?")])
    lines_before = shown_card_lines(column)
    deleted = []
    column.session_deleted.connect(deleted.append)
    QTest.mouseClick(column.delete_button("alpha"), Qt.MouseButton.LeftButton)
    assert shown_card_lines(column) == []

    QTest.mouseClick(column.delete_answer_button("alpha", "no"), Qt.MouseButton.LeftButton)

    assert deleted == []
    assert column.name_to_delete is None
    assert lines_before != []
    assert shown_card_lines(column) == lines_before


def test_the_question_stays_when_the_same_cards_show_again(application):
    cards = [card("alpha", CardState.IDLE), card("beta", CardState.IDLE)]
    column = shown_cards(cards)
    QTest.mouseClick(column.delete_button("alpha"), Qt.MouseButton.LeftButton)

    column.show_cards(cards)
    assert card_asks_to_delete(column, "alpha")

    column.show_cards([card("beta", CardState.IDLE)])
    assert column.name_to_delete is None


def test_a_click_on_the_delete_button_does_not_connect(application):
    column = shown_cards([card("alpha", CardState.IDLE)])
    chosen = []
    column.session_chosen.connect(chosen.append)

    QTest.mouseClick(column.delete_button("alpha"), Qt.MouseButton.LeftButton)
    question = column.findChild(QtWidgets.QLabel, "deleteQuestion")
    QTest.mouseClick(question, Qt.MouseButton.LeftButton)
    QTest.mouseClick(column.delete_answer_button("alpha", "no"), Qt.MouseButton.LeftButton)
    QTest.mouseClick(column.delete_button("alpha"), Qt.MouseButton.LeftButton)
    QTest.mouseClick(column.delete_answer_button("alpha", "yes"), Qt.MouseButton.LeftButton)

    assert chosen == []

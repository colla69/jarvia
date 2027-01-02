import re
import threading
import time
from datetime import datetime

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QKeySequence, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from jarvia.claude_brain import BrainChoice  # noqa: E402
from jarvia.connection import Connection  # noqa: E402
from jarvia.desk.chat_view import LINE_SEPARATOR, ChatLine, ChatSide, ChatView  # noqa: E402
from jarvia.desk.orb import ORB_SIZE_PIXELS, OrbWidget  # noqa: E402
from jarvia.desk.state import DeskState  # noqa: E402
from jarvia.desk.window import (  # noqa: E402
    SPEAKING_GAP_MILLISECONDS,
    WINDOW_SIZE,
    ConversationWindow,
)
from jarvia.session_board import Card, CardState  # noqa: E402
from jarvia.session_text import SessionTextLine, TextKind  # noqa: E402
from jarvia.terminal_typing import TypingRefused  # noqa: E402
from jarvia.threads import LineAuthor, Thread, ThreadLine  # noqa: E402

WAIT_SECONDS = 2


@pytest.fixture(scope="module")
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def window(application):
    created = ConversationWindow("Friday")
    yield created
    created.end_conversation()
    created.deleteLater()


def type_and_press_enter(window, text):
    line = window.input_line
    line.setPlainText(text)
    QTest.keyClick(line, Qt.Key.Key_Return)


def wait_until(condition):
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, "the window did not change in time"
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def test_a_sent_line_reaches_the_conversation(window):
    window.show()

    type_and_press_enter(window, "How is the build?")

    assert window.next_utterance() == "How is the build?"
    assert window.shown_text.startswith("You: How is the build?")


def test_an_empty_line_sends_nothing(window):
    window.show()

    type_and_press_enter(window, "   ")
    window.end_conversation()

    assert window.next_utterance() is None
    assert window.shown_text == ""


def test_the_input_line_is_empty_after_enter(window):
    window.show()

    type_and_press_enter(window, "Hello")

    assert window.input_line.text() == ""


def test_shift_enter_starts_a_new_line_and_sends_nothing(window):
    window.show()
    QTest.keyClicks(window.input_line, "first")

    QTest.keyClick(window.input_line, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    window.end_conversation()

    assert window.input_line.text() == "first\n"
    assert window.next_utterance() is None


def test_enter_sends_all_lines_as_one_request(window):
    window.show()
    QTest.keyClicks(window.input_line, "first")
    QTest.keyClick(window.input_line, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClicks(window.input_line, "second")

    QTest.keyClick(window.input_line, Qt.Key.Key_Return)

    assert window.next_utterance() == "first\nsecond"
    assert window.input_line.text() == ""


def test_the_enter_key_of_the_number_pad_sends_too(window):
    window.show()
    QTest.keyClicks(window.input_line, "Hello")

    QTest.keyClick(window.input_line, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)

    assert window.next_utterance() == "Hello"
    assert window.input_line.text() == ""


def test_only_line_breaks_send_nothing(window):
    window.show()

    type_and_press_enter(window, " \n\n  \n")
    window.end_conversation()

    assert window.next_utterance() is None
    assert window.shown_text == ""


def test_the_input_field_grows_up_to_five_lines_and_shrinks_after_enter(window):
    window.show()
    line = window.input_line
    empty_height = line.height()

    line.setPlainText("one\ntwo\nthree")
    three_lines_height = line.height()
    line.setPlainText("1\n2\n3\n4\n5")
    five_lines_height = line.height()
    line.setPlainText("1\n2\n3\n4\n5\n6\n7\n8")
    eight_lines_height = line.height()
    QTest.keyClick(line, Qt.Key.Key_Return)

    assert empty_height < three_lines_height < five_lines_height
    assert eight_lines_height == five_lines_height
    assert line.height() == empty_height


def test_the_owner_line_keeps_its_line_breaks(window):
    window.show()

    type_and_press_enter(window, "first\nsecond")

    assert window.shown_chat_lines[-1].text == "first\nsecond"


def test_escape_in_the_input_field_hides_the_window(window):
    window.show()

    QTest.keyClick(window.input_line, Qt.Key.Key_Escape)

    assert not window.isVisible()


def test_say_from_another_thread_adds_a_line_with_the_name(window):
    window.show()

    speaker = threading.Thread(target=window.say, args=("It is done.",))
    speaker.start()
    speaker.join()

    wait_until(lambda: "Friday: It is done." in window.shown_text)


def test_the_blocks_stand_apart_with_an_empty_line(window):
    window.show()
    type_and_press_enter(window, "How is the build?")
    window.next_utterance()

    window.say("It is done.")
    window.say("Tests pass.")
    wait_until(lambda: "Tests pass." in window.shown_text)
    type_and_press_enter(window, "Thanks")

    assert window.shown_text.splitlines()[:6] == [
        "You: How is the build?",
        "",
        "Friday: It is done.",
        "Friday: Tests pass.",
        "",
        "You: Thanks",
    ]


def test_the_view_says_that_jarvia_thinks_until_the_answer_starts(window):
    window.show()

    type_and_press_enter(window, "How is the build?")
    window.next_utterance()

    assert window.state == DeskState.THINKING
    assert window.shown_text.splitlines()[-1] == "Friday is thinking …"

    window.say("It is done.")
    wait_until(lambda: "It is done." in window.shown_text)

    # Without a sound, Jarvia still works on the answer.
    assert window.state == DeskState.THINKING
    assert window.shown_text.splitlines()[-1] == "Friday is thinking …"

    window.report_speaking_started()
    wait_until(lambda: window.state == DeskState.SPEAKING)

    assert "thinking" not in window.shown_text


def test_the_whole_talk_shows_the_owner_right_and_jarvia_left(window):
    window.resize(900, 640)
    window.show()
    type_and_press_enter(window, "How is the build?")
    window.next_utterance()
    window.report_speaking_started()
    window.say("It is done.")
    window.say("Tests pass.")
    wait_until(lambda: "Tests pass." in window.shown_text)
    QtWidgets.QApplication.processEvents()

    lines = window.shown_chat_lines
    assert [(line.side, line.name, line.text) for line in lines] == [
        (ChatSide.OWNER, "You", "How is the build?"),
        (ChatSide.OTHER, "Friday", "It is done.\nTests pass."),
    ]
    assert re.fullmatch(r"\d\d:\d\d", lines[0].time_text)
    talk_view = next(view for view in window.findChildren(ChatView) if view.isVisible())
    alignments = chat_alignments(talk_view)
    assert alignments["How is the build?"] == Qt.AlignmentFlag.AlignRight
    assert alignments[f"It is done.{LINE_SEPARATOR}Tests pass."] == Qt.AlignmentFlag.AlignLeft


def chat_alignments(view: ChatView) -> dict[str, Qt.AlignmentFlag]:
    """The side that each block of the chat stands on, by its text."""
    alignments = {}
    block = view.document().begin()
    while block.isValid():
        horizontal = block.blockFormat().alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        alignments[block.text()] = horizontal
        block = block.next()
    return alignments


def test_the_text_heard_so_far_is_a_speaking_bubble_and_thinking_is_a_note(window):
    window.report_heard_so_far("Is the")
    wait_until(lambda: window.shown_text.endswith("You: Is the …"))

    assert window.shown_chat_lines == [ChatLine(ChatSide.OWNER_SPEAKING, "", "", "Is the …")]

    window.hear("Is the build green?")
    window.next_utterance()
    wait_until(lambda: window.state == DeskState.THINKING)

    assert window.shown_chat_lines[-1] == ChatLine(ChatSide.NOTE, "", "", "Friday is thinking …")
    assert window.shown_chat_lines[0].side == ChatSide.OWNER
    assert window.shown_chat_lines[0].text == "Is the build green?"
    sides = [line.side for line in window.shown_chat_lines]
    assert ChatSide.OWNER_SPEAKING not in sides


def test_a_line_sent_during_an_answer_makes_jarvia_think_once_it_is_taken(window):
    window.show()
    type_and_press_enter(window, "How is the build?")
    window.next_utterance()
    window.say("It is done.")
    window.report_speaking_started()
    QtWidgets.QApplication.processEvents()

    type_and_press_enter(window, "What did I miss?")

    assert window.state == DeskState.SPEAKING

    window.report_speaking_ended()
    wait_until(lambda: window.state == DeskState.THINKING)
    assert window.next_utterance() == "What did I miss?"

    assert window.state == DeskState.THINKING
    assert window.shown_text.splitlines()[-1] == "Friday is thinking …"


def test_closing_the_window_hides_it_and_does_not_quit(window):
    quit_requests = []
    window.quit_requested.connect(lambda: quit_requests.append(True))
    window.show()

    window.close()

    assert not window.isVisible()
    assert quit_requests == []


def test_without_a_tray_closing_the_window_quits(application):
    window = ConversationWindow("Friday", closing_quits=True)
    quit_requests = []
    window.quit_requested.connect(lambda: quit_requests.append(True))
    window.show()

    window.close()

    assert quit_requests == [True]


def test_without_a_tray_escape_quits(application):
    window = ConversationWindow("Friday", closing_quits=True)
    quit_requests = []
    window.quit_requested.connect(lambda: quit_requests.append(True))
    window.show()

    QTest.keyClick(window, Qt.Key.Key_Escape)

    assert quit_requests == [True]


def test_escape_hides_the_window(window):
    window.show()

    QTest.keyClick(window, Qt.Key.Key_Escape)

    assert not window.isVisible()


def test_a_line_said_while_hidden_gives_a_notification_until_the_window_opens(window):
    notifications = []
    window.said_while_hidden.connect(notifications.append)

    window.say("The deploy has finished.")
    wait_until(lambda: notifications)

    assert notifications == ["The deploy has finished."]
    assert window.state == DeskState.UNREAD

    window.show()

    assert window.state == DeskState.IDLE


def test_a_line_said_in_the_open_window_gives_no_notification(window):
    notifications = []
    window.said_while_hidden.connect(notifications.append)
    window.show()

    window.say("The deploy has finished.")
    wait_until(lambda: "deploy" in window.shown_text)

    assert notifications == []


def test_a_brain_failure_shows_the_failed_state(window):
    window.report_brain_failure()

    wait_until(lambda: window.state == DeskState.FAILED)


def test_after_a_failed_conversation_the_window_takes_no_more_lines(window):
    window.show()
    window.report_conversation_failure("The brain could not be started.")
    wait_until(lambda: "could not be started" in window.shown_note)

    window.send("Hello?")
    window.end_conversation()

    assert window.next_utterance() is None
    assert window.state == DeskState.FAILED
    assert "You: Hello?" not in window.shown_text


def test_quit_makes_next_utterance_return_none(window):
    answers = []
    listener = threading.Thread(target=lambda: answers.append(window.next_utterance()))
    listener.start()

    window.end_conversation()
    listener.join(WAIT_SECONDS)

    assert answers == [None]


def test_a_heard_line_from_another_thread_reaches_the_conversation(window):
    # next_utterance waits on a queue, so it runs in a thread of its own: the main thread must
    # process the Qt events that carry the heard line.
    answers = []
    threading.Thread(target=lambda: answers.append(window.next_utterance()), daemon=True).start()
    threading.Thread(target=window.hear, args=("Is the build green?",)).start()

    wait_until(lambda: answers == ["Is the build green?"])
    wait_until(lambda: "You: Is the build green?" in window.shown_text)


def test_a_reported_note_from_another_thread_reaches_the_foot(window):
    threading.Thread(target=window.report_note, args=("The voice does not work.",)).start()

    wait_until(lambda: window.shown_note == "The voice does not work.")


def test_a_note_shows_at_the_foot_of_the_session_list(application):
    window = ConversationWindow("Friday", session_cards=lambda: [])

    window.show_note("No sound output has a made-up name.")

    assert window.session_cards_column.shown_note == "No sound output has a made-up name."
    assert window.shown_note == "No sound output has a made-up name."
    window.show_note("")
    assert window.shown_note == ""
    window.end_conversation()
    window.deleteLater()


def test_a_note_is_not_part_of_the_whole_talk(window):
    window.say("The deploy has finished.")
    wait_until(lambda: "deploy" in window.shown_text)

    window.show_note("A made-up note.")

    assert "A made-up note." not in window.shown_text
    assert all("A made-up note." not in line.text for line in window.shown_chat_lines)


def test_the_window_shows_listening_while_an_utterance_is_recorded(window):
    window.report_listening_started()
    wait_until(lambda: window.state == DeskState.LISTENING)

    window.report_listening_ended()
    wait_until(lambda: window.state == DeskState.IDLE)


def test_a_spoken_notice_shows_speaking_for_as_long_as_it_is_heard(window):
    window.show()
    window.say("The build is done.")
    threading.Thread(target=window.report_speaking_started).start()
    wait_until(lambda: window.state == DeskState.SPEAKING)

    threading.Thread(target=window.report_speaking_ended).start()
    wait_until(lambda: window.state == DeskState.IDLE)


def test_two_sentences_right_after_each_other_keep_the_orb_on_speaking(window):
    shown_states = []
    window.state_changed.connect(shown_states.append)
    window.report_speaking_started()
    QtWidgets.QApplication.processEvents()

    window.report_speaking_ended()
    QtWidgets.QApplication.processEvents()
    window.report_speaking_started()
    QtWidgets.QApplication.processEvents()
    time.sleep(SPEAKING_GAP_MILLISECONDS / 1000 + 0.1)
    QtWidgets.QApplication.processEvents()

    assert set(shown_states) == {DeskState.SPEAKING}


def test_what_was_heard_so_far_shows_until_the_whole_line_arrives(window):
    threading.Thread(target=window.report_heard_so_far, args=("Is the",)).start()
    wait_until(lambda: window.shown_text.endswith("You: Is the …"))

    window.report_heard_so_far("Is the build")
    wait_until(lambda: window.shown_text.endswith("You: Is the build …"))

    window.hear("Is the build green?")
    wait_until(lambda: "You: Is the build green?" in window.shown_text)
    assert "build …" not in window.shown_text


def test_what_is_left_from_an_utterance_that_came_to_nothing_goes_away(window):
    window.report_heard_so_far("Hm")
    wait_until(lambda: "You: Hm …" in window.shown_text)

    window.report_listening_started()
    wait_until(lambda: "Hm" not in window.shown_text)


def test_the_waiting_lines_appear_with_a_wait_and_are_gone_without_one(application):
    lines = ["Waiting for alpha, 3 min"]
    window = ConversationWindow("Friday", waiting_lines=lambda: list(lines))
    window.show()
    shown_with_a_wait = window.shown_waiting_text

    lines.clear()
    window.refresh_waiting_lines()

    assert shown_with_a_wait == "Waiting for alpha, 3 min"
    assert window.shown_waiting_text == ""
    window.end_conversation()
    window.deleteLater()


def test_a_waiting_line_shows_a_session_name_as_plain_text(application):
    window = ConversationWindow("Friday", waiting_lines=lambda: ["Waiting for <b>alpha</b>"])
    window.show()

    label = next(
        label
        for label in window.findChildren(QtWidgets.QLabel)
        if label.text() == "Waiting for <b>alpha</b>"
    )

    assert label.textFormat() == Qt.TextFormat.PlainText
    window.end_conversation()
    window.deleteLater()


def test_without_waiting_lines_the_window_shows_none(window):
    window.show()

    assert window.shown_waiting_text == ""


def test_while_words_are_heard_the_last_line_is_the_owner_speaking(window):
    window.show()
    threading.Thread(target=window.report_heard_so_far, args=("Is the",)).start()
    wait_until(lambda: window.shown_chat_lines[-1:] != [])

    window.report_heard_so_far("Is the build")
    QtWidgets.QApplication.processEvents()

    last_line = window.shown_chat_lines[-1]
    assert last_line.side == ChatSide.OWNER_SPEAKING
    assert last_line.text.endswith(" …")
    assert last_line.text == "Is the build …"

    window.hear("Is the build green?")
    QtWidgets.QApplication.processEvents()

    owner_lines = [line for line in window.shown_chat_lines if line.side == ChatSide.OWNER]
    assert owner_lines[-1].text == "Is the build green?"
    sides = [line.side for line in window.shown_chat_lines]
    assert ChatSide.OWNER_SPEAKING not in sides


def test_an_answer_of_three_sentences_grows_in_one_line_and_shows_once(window):
    window.show()
    type_and_press_enter(window, "How is the build?")
    window.next_utterance()
    sentences = ["It is done.", "Tests pass.", "The deploy is next."]

    shown_while_speaking = []
    for sentence in sentences:
        window.say(sentence)
        wait_until(lambda sentence=sentence: sentence in window.shown_text)
        jarvia_lines = [line for line in window.shown_chat_lines if line.side == ChatSide.OTHER]
        shown_while_speaking.append([line.text for line in jarvia_lines])
    threading.Thread(target=window.next_utterance).start()
    wait_until(lambda: window.state == DeskState.IDLE)

    assert shown_while_speaking == [
        ["It is done."],
        ["It is done.\nTests pass."],
        ["It is done.\nTests pass.\nThe deploy is next."],
    ]
    all_chat_text = "\n".join(line.text for line in window.shown_chat_lines)
    assert all_chat_text.count("Tests pass.") == 1


def test_a_sentence_that_looks_like_html_shows_as_it_is(window):
    window.show()
    type_and_press_enter(window, "How is the build?")
    window.next_utterance()

    window.report_speaking_started()
    window.say("Use <b> for bold.")
    wait_until(lambda: "Use <b> for bold." in window.shown_text)

    assert window.shown_chat_lines[-1].text == "Use <b> for bold."


def test_a_notice_after_the_answer_stands_in_a_new_bubble(window):
    window.show()
    type_and_press_enter(window, "How is the build?")
    window.next_utterance()
    window.say("It is done.")
    wait_until(lambda: "It is done." in window.shown_text)
    threading.Thread(target=window.next_utterance).start()
    wait_until(lambda: window.state == DeskState.IDLE)

    window.say("The deploy has finished.")
    wait_until(lambda: "deploy" in window.shown_text)

    jarvia_texts = [line.text for line in window.shown_chat_lines if line.side == ChatSide.OTHER]
    assert jarvia_texts == ["It is done.", "The deploy has finished."]


def test_the_two_mute_buttons_show_an_icon_and_no_text(window):
    for button in (window.voice_mute_button, window.mic_mute_button):
        assert button.text() == ""
        assert not button.icon().isNull()


def test_each_button_has_its_name_as_tooltip_and_accessible_name(window):
    names = {
        "Mute voice": window.voice_mute_button,
        "Mute mic": window.mic_mute_button,
    }
    for name, button in names.items():
        assert button.toolTip() == name
        assert button.accessibleName() == name


def test_the_mute_buttons_stand_right_of_the_input_line(window):
    window.show()
    window.show_mute_buttons(*MuteCalls().functions())
    wait_until(lambda: window.mic_mute_button.isVisible())

    assert window.input_line.x() < window.voice_mute_button.x()
    assert window.voice_mute_button.x() < window.mic_mute_button.x()


@pytest.mark.parametrize(
    ("which", "free_tip", "muted_tip"),
    [("voice", "Mute voice", "Voice off"), ("mic", "Mute mic", "Mic off")],
)
def test_a_pressed_mute_button_shows_the_muted_icon_and_tip_and_a_free_one_the_first(
    window, which, free_tip, muted_tip
):
    window.show_mute_buttons(*MuteCalls().functions())
    button = window.voice_mute_button if which == "voice" else window.mic_mute_button
    free_icon = button.icon().cacheKey()

    button.click()
    assert button.icon().cacheKey() != free_icon
    assert button.toolTip() == muted_tip
    assert button.accessibleName() == muted_tip

    button.click()
    assert button.icon().cacheKey() == free_icon
    assert button.toolTip() == free_tip
    assert button.accessibleName() == free_tip


class MuteCalls:
    """Notes which of the four mute functions the window calls."""

    def __init__(self):
        self.calls = []

    def functions(self):
        return (
            lambda: self.calls.append("mute voice"),
            lambda: self.calls.append("unmute voice"),
            lambda: self.calls.append("mute listening"),
            lambda: self.calls.append("unmute listening"),
        )


def test_the_mute_buttons_are_hidden_until_the_voice_asks_for_them(window):
    window.show()

    assert not window.voice_mute_button.isVisibleTo(window)
    assert not window.mic_mute_button.isVisibleTo(window)

    window.show_mute_buttons(*MuteCalls().functions())
    wait_until(lambda: window.voice_mute_button.isVisibleTo(window))

    assert window.mic_mute_button.isVisibleTo(window)


def test_the_voice_button_calls_mute_and_then_unmute_and_changes_its_tip(window):
    mute_calls = MuteCalls()
    window.show_mute_buttons(*mute_calls.functions())
    button = window.voice_mute_button
    assert button.toolTip() == "Mute voice"

    button.click()
    assert mute_calls.calls == ["mute voice"]
    assert button.toolTip() == "Voice off"

    button.click()
    assert mute_calls.calls == ["mute voice", "unmute voice"]
    assert button.toolTip() == "Mute voice"


def test_the_mic_button_calls_mute_and_then_unmute_and_changes_its_tip(window):
    mute_calls = MuteCalls()
    window.show_mute_buttons(*mute_calls.functions())
    button = window.mic_mute_button
    assert button.toolTip() == "Mute mic"

    button.click()
    assert mute_calls.calls == ["mute listening"]
    assert button.toolTip() == "Mic off"

    button.click()
    assert mute_calls.calls == ["mute listening", "unmute listening"]
    assert button.toolTip() == "Mute mic"


def test_a_typed_line_is_still_sent_while_the_mic_is_muted(window):
    window.show()
    window.show_mute_buttons(*MuteCalls().functions())
    window.mic_mute_button.click()

    type_and_press_enter(window, "How is the build?")

    assert window.next_utterance() == "How is the build?"


def test_the_state_word_follows_the_state(window):
    window.report_listening_started()
    wait_until(lambda: window.state == DeskState.LISTENING)
    label = next(
        label
        for label in window.findChildren(QtWidgets.QLabel)
        if label.objectName() == "stateWord"
    )

    assert label.text() == "LISTENING"

    window.report_listening_ended()
    wait_until(lambda: window.state == DeskState.IDLE)

    assert label.text() == ""


def test_a_sound_level_from_another_thread_reaches_the_orb(window):
    orb = window.findChild(OrbWidget)

    threading.Thread(target=window.report_sound_level, args=(0.7,)).start()

    wait_until(lambda: orb.shown_level == 0.7)


def test_the_orb_moves_only_while_visible_and_in_a_moving_state(window):
    orb = window.findChild(OrbWidget)
    window.show()

    assert not orb.is_moving

    window.report_listening_started()
    wait_until(lambda: orb.is_moving)

    window.hide()
    assert not orb.is_moving


@pytest.fixture
def window_with_columns(application):
    """Make a window whose columns show these board cards and no threads."""
    created = []

    def create(session_cards):
        new_window = ConversationWindow(
            "Friday",
            session_cards=session_cards,
            thread_list=lambda: [],
            thread_lines=lambda title: [],
        )
        created.append(new_window)
        return new_window

    yield create
    for old_window in created:
        old_window.hide()
        old_window.end_conversation()
        old_window.deleteLater()


def test_a_click_on_yes_answers_the_session_in_the_conversation(window_with_columns):
    board_cards = [
        Card("beta", CardState.WORKING, "", time.time()),
        Card("alpha", CardState.ASKS, "Delete the old copies?", time.time()),
    ]
    window = window_with_columns(lambda: board_cards)
    window.show()

    yes_button = window.happened_column.answer_button("yes")
    QTest.mouseClick(yes_button, Qt.MouseButton.LeftButton)

    assert window.next_utterance() == "Answer for alpha: yes"


def test_an_asks_card_without_a_text_shows_no_question_and_no_answer_buttons(
    window_with_columns,
):
    window = window_with_columns(lambda: [Card("gamma", CardState.ASKS, "", time.time())])
    window.show()

    assert not window.happened_column.shows_question
    assert not window.happened_column.answer_button("yes").isVisibleTo(window)
    assert not window.happened_column.answer_button("no").isVisibleTo(window)


def test_the_first_asks_card_with_a_text_is_the_question(window_with_columns):
    board_cards = [
        Card("gamma", CardState.ASKS, "", time.time()),
        Card("alpha", CardState.ASKS, "Delete the old copies?", time.time()),
    ]
    window = window_with_columns(lambda: board_cards)
    window.show()

    QTest.mouseClick(window.happened_column.answer_button("yes"), Qt.MouseButton.LeftButton)

    assert window.happened_column.shows_question
    assert window.next_utterance() == "Answer for alpha: yes"


def test_without_providers_the_columns_are_hidden(window):
    window.show()

    assert not window.shows_columns


def test_with_providers_the_columns_show(window_with_columns):
    window = window_with_columns(lambda: [])
    window.show()

    assert window.shows_columns
    assert window.session_cards_column.shows_empty_line


def test_a_narrow_window_hides_the_columns(window_with_columns):
    window = window_with_columns(lambda: [])
    window.show()

    window.resize(700, 640)

    wait_until(lambda: not window.shows_columns)


def test_the_columns_read_the_board_again_while_the_window_is_visible(window_with_columns):
    board_cards = []
    window = window_with_columns(lambda: list(board_cards))
    window.show()

    board_cards.append(Card("alpha", CardState.IDLE, "", time.time()))

    # The window reads the board every 2 seconds.
    deadline = time.monotonic() + 3
    while window.session_cards_column.shown_card_names != ["alpha"]:
        assert time.monotonic() < deadline, "the window did not read the board again"
        QtWidgets.QApplication.processEvents()
        time.sleep(0.05)


def test_a_hidden_window_does_not_read_the_board(window_with_columns):
    reads = []

    def read_board():
        reads.append("read")
        return []

    window = window_with_columns(read_board)
    window.show()
    window.hide()
    reads.clear()

    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.05)

    assert reads == []


@pytest.fixture
def connected_window(application):
    """A window with board cards for alpha and beta, and its connection.

    The thread `session alpha` has one line, and the thread `mail` too.
    """
    board_cards = [
        Card("alpha", CardState.IDLE, "", time.time()),
        Card("beta", CardState.WORKING, "", time.time()),
    ]
    thread_lines = {
        "session alpha": [ThreadLine(datetime(2030, 5, 1, 9, 30), LineAuthor.NOTICE, "done.")],
        "mail": [ThreadLine(datetime(2030, 5, 1, 9, 0), LineAuthor.NOTICE, "Two new mails.")],
    }
    connection = Connection()
    created = ConversationWindow(
        "Friday",
        session_cards=lambda: board_cards,
        thread_list=lambda: [
            Thread(title, lines[-1], len(lines)) for title, lines in thread_lines.items()
        ],
        thread_lines=lambda title: thread_lines.get(title, []),
        connection=connection,
    )
    created.show()
    yield created, connection
    created.hide()
    created.end_conversation()
    created.deleteLater()


def click_card(window, session_name):
    QtWidgets.QApplication.processEvents()
    shown_cards = [
        frame
        for frame in window.session_cards_column.findChildren(QtWidgets.QFrame, "sessionCard")
        if frame.isVisible()
    ]
    [card] = [
        frame
        for frame in shown_cards
        if frame.findChild(QtWidgets.QLabel, "cardName").text() == session_name
    ]
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)


def test_a_click_on_a_card_connects_to_the_session(connected_window):
    window, connection = connected_window

    click_card(window, "alpha")

    assert connection.connected_to == "alpha"
    assert window.shown_top_bar_name() == "alpha"
    assert window.session_cards_column.connected_card_name == "alpha"


def assert_the_middle_shows_jarvia(window):
    QtWidgets.QApplication.processEvents()
    assert window.shown_top_bar_name() == "Friday"
    assert not window.back_button.isVisibleTo(window)
    assert window.shows_whole_talk
    assert window.whole_talk_height > window.height() / 2
    assert not window.shows_session_text


def test_without_a_connection_the_whole_talk_fills_the_middle(connected_window):
    window, connection = connected_window

    assert_the_middle_shows_jarvia(window)


def test_a_connected_session_fills_the_middle(connected_window):
    window, connection = connected_window

    click_card(window, "alpha")
    QtWidgets.QApplication.processEvents()

    assert window.shown_top_bar_name() == "alpha"
    assert window.back_button.isVisibleTo(window)
    assert window.shown_parts_of_jarvia == ["orb", "state word"]
    assert window.shows_session_text
    assert window.session_text_height > window.height() / 2


def test_back_to_jarvia_shows_the_whole_talk_again(connected_window):
    window, connection = connected_window
    click_card(window, "alpha")
    QtWidgets.QApplication.processEvents()

    QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)

    assert_the_middle_shows_jarvia(window)


def test_the_orb_is_24_pixels_in_both_states(connected_window):
    window, connection = connected_window
    QtWidgets.QApplication.processEvents()
    size_without_a_connection = window.orb.size()

    click_card(window, "alpha")
    QtWidgets.QApplication.processEvents()

    assert ORB_SIZE_PIXELS == 24
    assert size_without_a_connection.width() == size_without_a_connection.height() == 24
    assert window.orb.width() == window.orb.height() == 24


def test_the_state_word_stands_in_the_top_bar_while_connected(connected_window):
    window, connection = connected_window
    click_card(window, "alpha")

    window.report_listening_started()
    QtWidgets.QApplication.processEvents()

    assert window.shown_state_word == "LISTENING"


def test_a_click_on_another_card_changes_the_session_at_once(connected_window):
    window, connection = connected_window
    changes = []
    connection.on_changed(lambda session_name, by_owner: changes.append(session_name))
    click_card(window, "alpha")

    click_card(window, "beta")

    assert changes == ["alpha", "beta"]
    assert window.shown_top_bar_name() == "beta"


def test_the_window_tells_the_connection_that_the_owner_changed_it(connected_window):
    window, connection = connected_window
    calls = []
    connection.on_changed(lambda *arguments: calls.append(arguments))

    click_card(window, "alpha")
    QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)

    assert calls == [("alpha", True), (None, True)]


def test_the_owner_line_names_the_connected_session(connected_window):
    window, connection = connected_window
    click_card(window, "alpha")

    type_and_press_enter(window, "Run the tests.")

    assert window.next_utterance() == "Run the tests."
    assert window.shown_text.startswith("You to alpha: Run the tests.")


def test_the_back_button_goes_back(connected_window):
    window, connection = connected_window
    click_card(window, "alpha")

    QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)

    assert connection.connected_to is None
    assert window.shown_top_bar_name() == "Friday"
    assert window.session_cards_column.connected_card_name is None


def test_a_change_from_another_thread_reaches_the_window(connected_window):
    window, connection = connected_window
    assert window.shown_top_bar_name() == "Friday"

    worker = threading.Thread(target=connection.connect, args=("beta",))
    worker.start()
    worker.join()
    wait_until(lambda: window.shown_top_bar_name() == "beta")

    worker = threading.Thread(target=connection.back)
    worker.start()
    worker.join()
    wait_until(lambda: window.shown_top_bar_name() == "Friday")


def test_an_answer_while_connected_is_not_shown_as_a_line_to_the_session(connected_window):
    window, connection = connected_window
    click_card(window, "alpha")

    window.happened_column.answered.emit("beta", "yes")

    assert window.next_utterance() == "Answer for beta: yes"
    assert window.shown_text.startswith("You: Answer for beta: yes")


def test_a_connection_leaves_the_right_column_as_it_was(connected_window):
    window, connection = connected_window
    feed = window.happened_column
    assert feed.shown_thread_titles == ["session alpha", "mail"]

    click_card(window, "alpha")

    assert feed.open_thread_title is None
    assert feed.shown_thread_titles == ["session alpha", "mail"]

    feed.thread_chosen.emit("mail")
    click_card(window, "beta")

    assert feed.open_thread_title == "mail"


def test_a_chosen_thread_opens_and_back_closes_it(connected_window):
    window, connection = connected_window
    feed = window.happened_column

    feed.thread_chosen.emit("mail")
    assert feed.shown_open_lines == ["09:00 Two new mails."]

    QTest.mouseClick(feed.back_button, Qt.MouseButton.LeftButton)
    assert feed.shown_thread_titles == ["session alpha", "mail"]


def test_the_window_closes_a_thread_that_is_gone(application):
    mail_lines = [ThreadLine(datetime(2030, 5, 1, 9, 0), LineAuthor.NOTICE, "Two new mails.")]
    window = ConversationWindow(
        "Friday",
        session_cards=lambda: [],
        thread_list=lambda: [Thread("mail", mail_lines[-1], 1)] if mail_lines else [],
        thread_lines=lambda title: list(mail_lines) if title == "mail" else [],
    )
    window.happened_column.thread_chosen.emit("mail")
    assert window.happened_column.open_thread_title == "mail"

    mail_lines.clear()
    window.refresh_columns()

    assert window.happened_column.open_thread_title is None
    assert window.happened_column.shown_thread_titles == []
    window.end_conversation()
    window.deleteLater()


def test_an_open_thread_that_was_renamed_stays_open_under_its_new_title(application):
    holiday_line = ThreadLine(datetime(2030, 5, 1, 9, 0), LineAuthor.OWNER, "Book the flight.")
    titles_by_lines = {"holiday plan": [holiday_line]}
    window = ConversationWindow(
        "Friday",
        session_cards=lambda: [],
        thread_list=lambda: [
            Thread(title, lines[-1], len(lines)) for title, lines in titles_by_lines.items()
        ],
        thread_lines=lambda title: list(titles_by_lines.get(title, [])),
        renamed_thread=lambda title: "june holiday" if title == "holiday plan" else None,
    )
    window.happened_column.thread_chosen.emit("holiday plan")

    titles_by_lines = {"june holiday": [holiday_line]}
    window.refresh_columns()

    assert window.happened_column.open_thread_title == "june holiday"
    assert window.happened_column.shown_open_lines == ["09:00 you: Book the flight."]
    window.end_conversation()
    window.deleteLater()


def test_an_answer_shows_a_link_in_the_chat(window):
    window.show()
    type_and_press_enter(window, "Which issue?")
    window.next_utterance()

    window.say("It is [issue 42](https://example.org/42).")
    wait_until(lambda: "issue 42" in window.shown_text)

    talk_view = next(view for view in window.findChildren(ChatView) if view.isVisible())
    assert 'href="https://example.org/42"' in talk_view.toHtml()


def bottom_in_window(window, widget):
    return widget.mapTo(window, widget.rect().bottomLeft()).y()


def test_the_orb_keeps_its_size_when_the_window_grows(window):
    window.show()
    QtWidgets.QApplication.processEvents()

    window.resize(WINDOW_SIZE[0], WINDOW_SIZE[1] + 300)
    QtWidgets.QApplication.processEvents()

    assert window.orb.width() == window.orb.height() == ORB_SIZE_PIXELS


def test_the_window_has_no_large_answer_and_no_owner_words_label(window):
    window.show()

    assert window.findChild(QtWidgets.QWidget, "lastAnswer") is None
    assert window.findChild(QtWidgets.QWidget, "ownerWords") is None


def test_a_long_answer_leaves_the_chat_taller_than_half_the_window(window):
    window.show()
    type_and_press_enter(window, "Tell me all.")
    window.next_utterance()

    window.say("word " * 600)
    wait_until(lambda: "word word" in window.shown_text)
    QtWidgets.QApplication.processEvents()

    assert window.whole_talk_height > window.height() / 2
    assert bottom_in_window(window, window.input_line) > window.height() - 60


@pytest.fixture
def window_with_threads(application):
    """A window with the threads `session alpha` and `mail`, and the titles it deleted."""
    thread_lines = {
        "session alpha": [ThreadLine(datetime(2030, 5, 1, 9, 30), LineAuthor.NOTICE, "done.")],
        "mail": [ThreadLine(datetime(2030, 5, 1, 9, 0), LineAuthor.NOTICE, "Two new mails.")],
    }
    deleted = []

    def delete_thread(title):
        deleted.append(title)
        thread_lines.pop(title, None)

    created = ConversationWindow(
        "Friday",
        session_cards=lambda: [],
        thread_list=lambda: [
            Thread(title, lines[-1], len(lines)) for title, lines in thread_lines.items()
        ],
        thread_lines=lambda title: thread_lines.get(title, []),
        delete_thread=delete_thread,
    )
    created.show()
    created.refresh_columns()
    yield created, deleted
    created.hide()
    created.end_conversation()
    created.deleteLater()


@pytest.fixture
def screenshot_window(application, tmp_path):
    created = ConversationWindow("Friday", screenshots_folder=tmp_path / "screenshots")
    created.show()
    yield created
    created.end_conversation()
    created.deleteLater()


def a_picture():
    picture = QImage(40, 20, QImage.Format.Format_RGB32)
    picture.fill(QColor("blue"))
    return picture


def press_the_paste_key(line):
    paste = QKeySequence.keyBindings(QKeySequence.StandardKey.Paste)[0]
    first_combination = paste[0]
    QTest.keyClick(line, first_combination.key(), first_combination.keyboardModifiers())


def paste_a_picture(window):
    QGuiApplication.clipboard().setImage(a_picture())
    press_the_paste_key(window.input_line)


def remove_buttons(window):
    return [
        button
        for button in window.findChildren(QtWidgets.QPushButton)
        if button.toolTip() == "Remove screenshot" and button.isVisibleTo(window)
    ]


def test_a_pasted_picture_waits_above_the_input_line(screenshot_window, tmp_path):
    paste_a_picture(screenshot_window)

    [path] = screenshot_window.waiting_screenshots
    assert path.parent == tmp_path / "screenshots"
    assert path.exists()
    assert screenshot_window.shows_screenshot_row
    assert len(remove_buttons(screenshot_window)) == 1
    preview = [
        label.pixmap()
        for label in screenshot_window.findChildren(QtWidgets.QLabel)
        if not label.pixmap().isNull()
    ]
    assert [pixmap.height() for pixmap in preview] == [64]


def test_enter_sends_the_text_with_the_picture(screenshot_window):
    paste_a_picture(screenshot_window)
    [path] = screenshot_window.waiting_screenshots

    type_and_press_enter(screenshot_window, "What do you see?")

    assert screenshot_window.next_utterance() == f"What do you see?\n[screenshot: {path}]"
    assert screenshot_window.waiting_screenshots == []
    assert not screenshot_window.shows_screenshot_row


def test_enter_sends_a_picture_without_a_text(screenshot_window):
    paste_a_picture(screenshot_window)
    [path] = screenshot_window.waiting_screenshots

    type_and_press_enter(screenshot_window, "")

    assert screenshot_window.next_utterance() == f"Look at this screenshot.\n[screenshot: {path}]"


def test_a_removed_picture_is_not_sent(screenshot_window):
    paste_a_picture(screenshot_window)
    [path] = screenshot_window.waiting_screenshots

    QTest.mouseClick(remove_buttons(screenshot_window)[0], Qt.MouseButton.LeftButton)
    type_and_press_enter(screenshot_window, "Hello")

    assert not path.exists()
    assert screenshot_window.next_utterance() == "Hello"
    assert not screenshot_window.shows_screenshot_row


def test_the_talk_shows_no_path_of_a_picture(screenshot_window):
    paste_a_picture(screenshot_window)
    paste_a_picture(screenshot_window)

    type_and_press_enter(screenshot_window, "Compare these")

    assert screenshot_window.shown_chat_lines[-1].text == "Compare these (2 screenshots)"
    assert screenshot_window.shown_text.startswith("You: Compare these (2 screenshots)")
    assert "screenshot:" not in screenshot_window.shown_text


def test_pasting_text_still_works(screenshot_window):
    QGuiApplication.clipboard().setText("pasted words")

    press_the_paste_key(screenshot_window.input_line)

    assert screenshot_window.input_line.text() == "pasted words"
    assert screenshot_window.waiting_screenshots == []


def test_a_pasted_text_keeps_its_line_breaks(window):
    window.show()
    QGuiApplication.clipboard().setText("first\nsecond")

    press_the_paste_key(window.input_line)
    window.end_conversation()

    assert window.input_line.text() == "first\nsecond"
    assert window.next_utterance() is None


def test_without_a_folder_a_pasted_picture_does_nothing(window):
    window.show()

    paste_a_picture(window)
    type_and_press_enter(window, "Hello")

    assert window.next_utterance() == "Hello"


def test_a_picture_that_cannot_be_saved_shows_a_note(application, tmp_path):
    not_a_folder = tmp_path / "file"
    not_a_folder.write_text("")
    window = ConversationWindow("Friday", screenshots_folder=not_a_folder)
    window.show()

    paste_a_picture(window)

    assert window.shown_note == "I could not save the screenshot."
    assert window.waiting_screenshots == []
    window.end_conversation()
    window.deleteLater()


def test_deleting_a_thread_calls_delete_thread_and_takes_the_row_away(window_with_threads):
    window, deleted = window_with_threads
    feed = window.happened_column
    assert feed.shown_thread_titles == ["session alpha", "mail"]

    QTest.mouseClick(feed.delete_button("session alpha"), Qt.MouseButton.LeftButton)
    QTest.mouseClick(feed.delete_answer_button("session alpha", "yes"), Qt.MouseButton.LeftButton)

    assert deleted == ["session alpha"]
    assert feed.shown_thread_titles == ["mail"]


def test_deleting_the_open_thread_goes_back_to_the_rows(window_with_threads):
    window, deleted = window_with_threads
    feed = window.happened_column
    feed.thread_chosen.emit("mail")
    assert feed.open_thread_title == "mail"

    QTest.mouseClick(feed.delete_button("mail"), Qt.MouseButton.LeftButton)
    QTest.mouseClick(feed.delete_answer_button("mail", "yes"), Qt.MouseButton.LeftButton)

    assert deleted == ["mail"]
    assert feed.open_thread_title is None
    assert feed.shown_thread_titles == ["session alpha"]


@pytest.fixture
def window_that_deletes_sessions(application):
    """A window with cards for alpha and beta. Deleting a session takes its card away.

    Yields the window, its connection, the deleted names and, for each name, whether the
    owner was still connected to it when it was deleted.
    """
    board_cards = [
        Card("alpha", CardState.IDLE, "", time.time()),
        Card("beta", CardState.WORKING, "", time.time()),
    ]
    connection = Connection()
    deleted = []
    connected_while_deleting = []
    notes = {"beta": "beta does not run on this machine."}

    def delete_session(session_name):
        connected_while_deleting.append(connection.connected_to == session_name)
        board_cards[:] = [card for card in board_cards if card.session_name != session_name]
        deleted.append(session_name)
        return notes.get(session_name, "")

    created = ConversationWindow(
        "Friday",
        session_cards=lambda: list(board_cards),
        thread_list=lambda: [],
        thread_lines=lambda title: [],
        delete_session=delete_session,
        connection=connection,
    )
    created.show()
    yield created, connection, deleted, connected_while_deleting
    created.hide()
    created.end_conversation()
    created.deleteLater()


def delete_card(window, session_name):
    column = window.session_cards_column
    QTest.mouseClick(column.delete_button(session_name), Qt.MouseButton.LeftButton)
    QTest.mouseClick(column.delete_answer_button(session_name, "yes"), Qt.MouseButton.LeftButton)


def test_deleting_a_session_calls_delete_session_with_its_name(window_that_deletes_sessions):
    window, connection, deleted, _ = window_that_deletes_sessions

    delete_card(window, "alpha")

    wait_until(lambda: window.session_cards_column.shown_card_names == ["beta"])
    assert deleted == ["alpha"]
    assert window.shown_note == ""


def test_deleting_the_connected_session_leaves_the_connection_first(
    window_that_deletes_sessions,
):
    window, connection, deleted, connected_while_deleting = window_that_deletes_sessions
    click_card(window, "alpha")
    assert connection.connected_to == "alpha"

    delete_card(window, "alpha")

    wait_until(lambda: deleted == ["alpha"])
    assert connected_while_deleting == [False]
    assert connection.connected_to is None
    assert window.shown_top_bar_name() == "Friday"


def test_the_note_of_delete_session_shows(window_that_deletes_sessions):
    window, _, deleted, _ = window_that_deletes_sessions

    delete_card(window, "beta")

    wait_until(lambda: window.shown_note == "beta does not run on this machine.")
    assert deleted == ["beta"]


class FakeSessionText:
    """Stands in for `SessionTextWatch`: it records each start and stop, and gives no lines."""

    def __init__(self):
        self.calls = []
        self.on_lines = None

    def start(self, session_name, on_lines):
        self.calls.append(("start", session_name))
        self.on_lines = on_lines

    def stop(self):
        self.calls.append(("stop",))

    def give(self, lines):
        """Hand over lines from another thread, as the watch does."""
        give_from_another_thread(self.on_lines, lines)


def give_from_another_thread(on_lines, lines):
    worker = threading.Thread(target=on_lines, args=(lines,))
    worker.start()
    worker.join()


@pytest.fixture
def session_text_window(application):
    """A window with board cards for alpha and beta, its connection and a fake session text."""
    board_cards = [
        Card("alpha", CardState.IDLE, "", time.time()),
        Card("beta", CardState.WORKING, "", time.time()),
    ]
    thread_lines = {
        "session alpha": [ThreadLine(datetime(2030, 5, 1, 9, 30), LineAuthor.NOTICE, "done.")],
    }
    connection = Connection()
    session_text = FakeSessionText()
    created = ConversationWindow(
        "Friday",
        session_cards=lambda: board_cards,
        thread_list=lambda: [
            Thread(title, lines[-1], len(lines)) for title, lines in thread_lines.items()
        ],
        thread_lines=lambda title: thread_lines.get(title, []),
        connection=connection,
        session_text=session_text,
    )
    created.show()
    yield created, connection, session_text
    created.hide()
    created.end_conversation()
    created.deleteLater()


def session_line(kind, text, minute=0):
    return SessionTextLine(kind, datetime(2030, 5, 1, 9, minute), text)


def test_connecting_starts_the_session_text_and_shows_its_lines(session_text_window):
    window, connection, session_text = session_text_window
    assert not window.shows_session_text

    click_card(window, "alpha")
    session_text.give(
        [
            session_line(TextKind.OWNER, "How is the build?"),
            session_line(TextKind.STEPS, "1 step: Bash: Run the tests", minute=1),
            session_line(TextKind.SESSION, "It is green.", minute=2),
        ]
    )
    wait_until(lambda: len(window.shown_session_lines) == 3)

    assert session_text.calls == [("stop",), ("start", "alpha")]
    assert window.shows_session_text
    assert window.shown_session_lines == [
        ChatLine(ChatSide.OWNER, "You", "09:00", "How is the build?"),
        ChatLine(ChatSide.NOTE, "", "09:01", "1 step: Bash: Run the tests"),
        ChatLine(ChatSide.OTHER, "alpha", "09:02", "It is green."),
    ]


def test_a_message_line_shows_on_the_owner_side_as_through_jarvia(session_text_window):
    window, connection, session_text = session_text_window
    click_card(window, "alpha")

    session_text.give([SessionTextLine(TextKind.MESSAGE, None, "Run the tests.")])
    wait_until(lambda: window.shown_session_lines != [])

    assert window.shown_session_lines == [
        ChatLine(ChatSide.OWNER, "Through Jarvia", "", "Run the tests.")
    ]


def test_without_a_file_the_view_shows_the_note_and_the_session_thread(session_text_window):
    window, connection, session_text = session_text_window
    click_card(window, "alpha")

    session_text.give(None)
    wait_until(lambda: window.shown_session_lines != [])

    assert window.shown_session_lines == [
        ChatLine(
            ChatSide.NOTE,
            "",
            "",
            "The full text of alpha is not on this machine. This is what went through Jarvia.",
        ),
        ChatLine(ChatSide.OTHER, "", "09:30", "done."),
    ]


def test_without_a_session_text_the_view_shows_the_note_at_once(connected_window):
    window, connection = connected_window

    click_card(window, "alpha")

    assert window.shows_session_text
    assert window.shown_session_lines[0].text.startswith("The full text of alpha is not")


def test_going_back_stops_the_session_text_and_hides_the_view(session_text_window):
    window, connection, session_text = session_text_window
    click_card(window, "alpha")

    QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)

    assert session_text.calls[-1] == ("stop",)
    assert not window.shows_session_text


def test_lines_of_a_session_no_longer_connected_are_dropped(session_text_window):
    window, connection, session_text = session_text_window
    click_card(window, "alpha")
    alpha_on_lines = session_text.on_lines
    click_card(window, "beta")

    give_from_another_thread(alpha_on_lines, [session_line(TextKind.OWNER, "Old.")])
    session_text.give([session_line(TextKind.OWNER, "New.")])
    wait_until(lambda: window.shown_session_lines != [])

    assert session_text.calls[-2:] == [("stop",), ("start", "beta")]
    assert [line.text for line in window.shown_session_lines] == ["New."]


def test_the_whole_talk_is_hidden_while_connected(session_text_window):
    window, connection, session_text = session_text_window
    assert window.shows_whole_talk

    click_card(window, "alpha")

    assert not window.shows_whole_talk

    QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)

    assert window.shows_whole_talk


class FakeBrainSettings:
    """The settings file of the model and the effort, kept in memory."""

    def __init__(self, choice, refusal=""):
        self.choice = choice
        self.refusal = refusal

    def current_choice(self):
        return self.choice

    def choose_model(self, model):
        if self.refusal:
            return self.refusal
        self.choice = BrainChoice(model, self.choice.effort)
        return ""

    def choose_effort(self, effort):
        if self.refusal:
            return self.refusal
        self.choice = BrainChoice(self.choice.model, effort)
        return ""


def window_with_brain_settings(settings, connection=None, session_text=None, session_models=None):
    created = ConversationWindow(
        "Friday",
        session_cards=lambda: [Card("alpha", CardState.IDLE, "", time.time())],
        connection=connection or Connection(),
        brain_settings=settings,
        session_text=session_text,
        session_models=session_models,
    )
    created.show()
    return created


def close_window(window):
    window.hide()
    window.end_conversation()
    window.deleteLater()


def menu_entries(menu):
    return [menu.itemText(index) for index in range(menu.count())]


def choose_entry(menu, text):
    index = menu.findText(text)
    menu.setCurrentIndex(index)
    menu.activated.emit(index)


def test_the_menus_show_the_settings(application):
    window = window_with_brain_settings(FakeBrainSettings(BrainChoice("sonnet", "high")))
    try:
        menus = window.brain_menus
        assert menus.isVisibleTo(window)
        assert menu_entries(menus.model_menu) == ["Default", "opus", "sonnet", "haiku", "fable"]
        assert menus.model_menu.currentText() == "sonnet"
        assert menu_entries(menus.effort_menu)[0] == "Default"
        assert menus.effort_menu.currentText() == "high"
    finally:
        close_window(window)


def test_the_model_menu_lists_a_full_model_name_from_the_settings(application):
    window = window_with_brain_settings(FakeBrainSettings(BrainChoice("claude-made-up-4-5", "")))
    try:
        assert menu_entries(window.brain_menus.model_menu)[-1] == "claude-made-up-4-5"
        assert window.brain_menus.model_menu.currentText() == "claude-made-up-4-5"
        assert window.brain_menus.effort_menu.currentText() == "Default"
    finally:
        close_window(window)


def test_a_choice_in_the_menus_writes_the_setting(application):
    settings = FakeBrainSettings(BrainChoice())
    window = window_with_brain_settings(settings)
    try:
        choose_entry(window.brain_menus.model_menu, "haiku")
        choose_entry(window.brain_menus.effort_menu, "low")

        assert settings.choice == BrainChoice("haiku", "low")
        assert window.brain_menus.model_menu.currentText() == "haiku"
    finally:
        close_window(window)


def test_a_refused_choice_shows_a_note_and_keeps_the_settings(application):
    settings = FakeBrainSettings(BrainChoice("opus", ""), refusal="I could not change it.")
    window = window_with_brain_settings(settings)
    try:
        choose_entry(window.brain_menus.model_menu, "haiku")

        assert window.shown_note == "I could not change it."
        assert window.brain_menus.model_menu.currentText() == "opus"
    finally:
        close_window(window)


def test_the_menus_follow_a_change_of_the_settings_file(application):
    settings = FakeBrainSettings(BrainChoice())
    window = window_with_brain_settings(settings)
    try:
        settings.choice = BrainChoice("opus", "max")
        window.brain_menus.refresh()

        assert window.brain_menus.model_menu.currentText() == "opus"
        assert window.brain_menus.effort_menu.currentText() == "max"
    finally:
        close_window(window)


def test_while_connected_the_menus_show_question_marks_greyed_out(application):
    connection = Connection()
    settings = FakeBrainSettings(BrainChoice("sonnet", "high"))
    window = window_with_brain_settings(settings, connection)
    try:
        click_card(window, "alpha")
        QtWidgets.QApplication.processEvents()
        menus = window.brain_menus
        assert menus.isVisibleTo(window)
        assert menu_entries(menus.model_menu) == ["?"]
        assert menu_entries(menus.effort_menu) == ["?"]
        assert not menus.model_menu.isEnabled()
        assert not menus.effort_menu.isEnabled()
        assert "/model" in menus.model_menu.toolTip()
        assert "alpha" in menus.model_menu.toolTip()

        menus.refresh()
        assert menu_entries(menus.model_menu) == ["?"]

        QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)
        QtWidgets.QApplication.processEvents()
        assert menus.model_menu.isEnabled()
        assert menus.model_menu.currentText() == "sonnet"
        assert menus.effort_menu.currentText() == "high"
        assert menus.model_menu.toolTip() == "The model of the helper"
    finally:
        close_window(window)


def test_while_connected_the_model_menu_shows_the_model_of_the_newest_answer(application):
    session_text = FakeSessionText()
    window = window_with_brain_settings(
        FakeBrainSettings(BrainChoice()), Connection(), session_text
    )
    try:
        click_card(window, "alpha")
        session_text.give(
            [
                SessionTextLine(TextKind.SESSION, None, "Hi.", "claude-opus-5-5"),
                SessionTextLine(TextKind.OWNER, None, "Again."),
                SessionTextLine(TextKind.SESSION, None, "Hi again.", "claude-sonnet-5-5"),
            ]
        )

        wait_until(lambda: window.brain_menus.model_menu.currentText() == "claude-sonnet-5-5")
        assert not window.brain_menus.model_menu.isEnabled()
        assert window.brain_menus.effort_menu.currentText() == "?"
    finally:
        close_window(window)


def test_the_answering_model_of_the_helper_waits_while_connected(application):
    window = window_with_brain_settings(FakeBrainSettings(BrainChoice()))
    try:
        click_card(window, "alpha")
        window.brain_menus.report_answering_model("made-up-model")
        QtWidgets.QApplication.processEvents()
        assert "made-up-model" not in window.brain_menus.model_menu.toolTip()

        QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)
        QtWidgets.QApplication.processEvents()
        assert "made-up-model" in window.brain_menus.model_menu.toolTip()
    finally:
        close_window(window)


def test_the_model_tooltip_names_the_answering_model(application):
    window = window_with_brain_settings(FakeBrainSettings(BrainChoice()))
    try:
        threading.Thread(target=window.report_answering_model, args=("made-up-model",)).start()

        wait_until(lambda: "made-up-model" in window.brain_menus.model_menu.toolTip())
    finally:
        close_window(window)


def test_without_brain_settings_the_window_has_no_menus(window):
    assert window.brain_menus is None


class FakeSessionModels:
    """Stands in for `SessionTyping`: it records each change, and types nothing."""

    def __init__(self, runs_in_terminal=True, refusal="", typing_may_end=None):
        self._runs_in_terminal = runs_in_terminal
        self._refusal = refusal
        # A `threading.Event` that holds each typing until it is set, or None.
        self._typing_may_end = typing_may_end
        self.changes = []

    def runs_in_terminal(self, session_name):
        return self._runs_in_terminal

    def change(self, session_name, choice):
        self.changes.append((session_name, choice))
        if self._typing_may_end is not None:
            self._typing_may_end.wait(WAIT_SECONDS)
        if self._refusal:
            raise TypingRefused(self._refusal)
        return f"I typed it into {session_name}."


def answer(text, model):
    return SessionTextLine(TextKind.SESSION, datetime(2027, 1, 2, 10, 0), text, model)


def connected_window_with_session_models(session_models, session_text=None):
    window = window_with_brain_settings(
        FakeBrainSettings(BrainChoice("sonnet", "high")),
        Connection(),
        session_text,
        session_models,
    )
    click_card(window, "alpha")
    wait_until(lambda: window.brain_menus.model_menu.isEnabled())
    return window


def test_the_menus_of_a_session_in_a_terminal_can_be_chosen(application):
    window = connected_window_with_session_models(FakeSessionModels())
    try:
        menus = window.brain_menus
        assert menu_entries(menus.model_menu) == ["?", "opus", "sonnet", "haiku", "fable"]
        assert menu_entries(menus.effort_menu) == ["?", "low", "medium", "high", "xhigh", "max"]
        assert menus.effort_menu.isEnabled()
        assert "/model" in menus.model_menu.toolTip()
    finally:
        close_window(window)


def test_a_chosen_model_is_typed_and_shown_until_the_next_answer(application):
    session_models = FakeSessionModels()
    session_text = FakeSessionText()
    window = connected_window_with_session_models(session_models, session_text)
    try:
        menus = window.brain_menus
        session_text.give([answer("Hi.", "claude-opus-5-5")])
        wait_until(lambda: menus.model_menu.currentText() == "claude-opus-5-5")

        choose_entry(menus.model_menu, "sonnet")
        wait_until(lambda: menus.model_menu.currentText() == "sonnet …")

        assert session_models.changes == [("alpha", BrainChoice("sonnet", ""))]
        assert window.shown_note == "I typed it into alpha."
        assert menus.model_menu.isEnabled()

        # The same answer again confirms nothing.
        session_text.give([answer("Hi.", "claude-opus-5-5")])
        QtWidgets.QApplication.processEvents()
        assert menus.model_menu.currentText() == "sonnet …"

        session_text.give(
            [answer("Hi.", "claude-opus-5-5"), answer("Hi again.", "claude-sonnet-5-5")]
        )
        wait_until(lambda: menus.model_menu.currentText() == "claude-sonnet-5-5")
    finally:
        close_window(window)


def test_a_chosen_effort_is_typed_and_stays_unconfirmed(application):
    session_models = FakeSessionModels()
    window = connected_window_with_session_models(session_models)
    try:
        choose_entry(window.brain_menus.effort_menu, "max")

        wait_until(lambda: window.brain_menus.effort_menu.currentText() == "max …")
        assert session_models.changes == [("alpha", BrainChoice("", "max"))]
    finally:
        close_window(window)


def test_a_refused_typing_shows_why_and_keeps_the_model(application):
    session_models = FakeSessionModels(refusal="alpha works or asks something.")
    window = connected_window_with_session_models(session_models)
    try:
        choose_entry(window.brain_menus.model_menu, "haiku")

        wait_until(lambda: window.shown_note == "alpha works or asks something.")
        wait_until(lambda: window.brain_menus.model_menu.isEnabled())
        assert window.brain_menus.model_menu.currentText() == "?"
    finally:
        close_window(window)


def test_the_entry_of_what_the_session_has_now_types_nothing(application):
    session_models = FakeSessionModels()
    window = connected_window_with_session_models(session_models)
    try:
        choose_entry(window.brain_menus.model_menu, "?")
        QtWidgets.QApplication.processEvents()

        assert session_models.changes == []
    finally:
        close_window(window)


def test_the_menus_of_a_session_in_no_terminal_stay_greyed_out(application):
    window = window_with_brain_settings(
        FakeBrainSettings(BrainChoice()), Connection(), None, FakeSessionModels(False)
    )
    try:
        click_card(window, "alpha")
        time.sleep(0.1)
        QtWidgets.QApplication.processEvents()

        assert not window.brain_menus.model_menu.isEnabled()
        assert not window.brain_menus.effort_menu.isEnabled()
    finally:
        close_window(window)


def test_going_back_gives_the_menus_to_the_helper_again(application):
    window = connected_window_with_session_models(FakeSessionModels())
    try:
        QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)
        QtWidgets.QApplication.processEvents()

        assert window.brain_menus.model_menu.currentText() == "sonnet"
        assert window.brain_menus.effort_menu.currentText() == "high"
    finally:
        close_window(window)


def test_the_mouse_wheel_over_a_menu_of_a_session_types_nothing(application):
    session_models = FakeSessionModels()
    window = connected_window_with_session_models(session_models)
    try:
        menu = window.brain_menus.model_menu
        wheel_down = QWheelEvent(
            QPointF(5, 5),
            QPointF(5, 5),
            QPoint(0, 0),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        QtWidgets.QApplication.sendEvent(menu, wheel_down)
        QtWidgets.QApplication.processEvents()

        assert session_models.changes == []
        assert menu.currentText() == "?"
    finally:
        close_window(window)


def test_a_second_choice_waits_for_the_typing_also_after_leaving_and_coming_back(application):
    typing_may_end = threading.Event()
    session_models = FakeSessionModels(typing_may_end=typing_may_end)
    window = connected_window_with_session_models(session_models)
    try:
        choose_entry(window.brain_menus.model_menu, "sonnet")
        wait_until(lambda: len(session_models.changes) == 1)

        QTest.mouseClick(window.back_button, Qt.MouseButton.LeftButton)
        click_card(window, "alpha")
        time.sleep(0.1)
        QtWidgets.QApplication.processEvents()
        assert not window.brain_menus.model_menu.isEnabled()
        choose_entry(window.brain_menus.effort_menu, "max")

        typing_may_end.set()
        wait_until(lambda: window.brain_menus.model_menu.isEnabled())
        assert session_models.changes == [("alpha", BrainChoice("sonnet", ""))]
    finally:
        typing_may_end.set()
        close_window(window)

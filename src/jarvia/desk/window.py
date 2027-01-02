"""The window: a top bar with a small orb, one chat under it, one input line below."""

import logging
import queue
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QHideEvent,
    QImage,
    QKeyEvent,
    QPixmap,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvia.connection import Connection, answer_line, is_for_the_connection
from jarvia.desk import style
from jarvia.desk.brain_menus import BrainMenus, BrainSettings, SessionModels
from jarvia.desk.button_icons import BUTTON_ICON_SIZE, ButtonIcon, button_icon
from jarvia.desk.chat_view import ChatLine, ChatSide, ChatView
from jarvia.desk.happened_feed import HappenedFeed, thread_chat_line
from jarvia.desk.orb import OrbWidget
from jarvia.desk.orb_motion import orb_look
from jarvia.desk.picture_input import PictureInput
from jarvia.desk.screenshots import save_screenshot, with_screenshots
from jarvia.desk.session_cards import SessionCards
from jarvia.desk.state import (
    OWNER_NAME,
    DeskState,
    DeskStatus,
    TalkLine,
    Transcript,
    notification_text,
)
from jarvia.mood import Mood
from jarvia.session_board import Card, CardState
from jarvia.session_text import MOST_TEXT_LINES, SessionTextLine, TextKind, newest_answer_of
from jarvia.threads import Thread, ThreadLine, session_thread_title

WINDOW_SIZE = (900, 640)
# The waiting lines change by the minute, so a new look every few seconds is enough.
WAITING_LINES_REFRESH_MILLISECONDS = 5000
# A new question on the board must show soon, and the files are small.
COLUMNS_REFRESH_MILLISECONDS = 2000
# A narrower window shows only the middle.
NARROWEST_WIDTH_WITH_COLUMNS = 800
# When the next sentence starts within this time after the last one ended, the orb stays on
# speaking, so it does not flicker between two sentences of one answer.
SPEAKING_GAP_MILLISECONDS = 500
MUTE_VOICE_BUTTON_TIP = "Mute voice"
VOICE_MUTED_BUTTON_TIP = "Voice off"
MUTE_MIC_BUTTON_TIP = "Mute mic"
MIC_MUTED_BUTTON_TIP = "Mic off"
BACK_BUTTON_TEXT = "Back to Jarvia"
REMOVE_SCREENSHOT_BUTTON_TIP = "Remove screenshot"
REMOVE_SCREENSHOT_BUTTON_TEXT = "×"
SCREENSHOT_NOT_SAVED_NOTE = "I could not save the screenshot."
# Small enough that a few previews fit in one row above the input line.
SCREENSHOT_PREVIEW_HEIGHT = 64
# The word next to the orb. A state that is not here shows no word.
STATE_WORDS = {
    DeskState.LISTENING: "LISTENING",
    DeskState.THINKING: "THINKING",
    DeskState.SPEAKING: "SPEAKING",
}
NO_SESSION_TEXT_NOTE = (
    "The full text of {name} is not on this machine. This is what went through Jarvia."
)
# Where each kind of line of a session stands, and the name above it.
SESSION_TEXT_PLACES = {
    TextKind.OWNER: (ChatSide.OWNER, OWNER_NAME),
    TextKind.MESSAGE: (ChatSide.OWNER, "Through Jarvia"),
    TextKind.SESSION: (ChatSide.OTHER, None),
    TextKind.STEPS: (ChatSide.NOTE, ""),
}

logger = logging.getLogger(__name__)


class SessionTextSource(Protocol):
    """Follows the text of one session. `SessionTextWatch` is one."""

    def start(
        self, session_name: str, on_lines: Callable[[list[SessionTextLine] | None], None]
    ) -> None: ...

    def stop(self) -> None: ...


class ConversationWindow(QWidget):
    """The listener and the speaker of `jarvia run`.

    A top bar shows a small orb, a name and the state word. Under it, one chat takes the rest
    of the height: the whole talk with Jarvia, or while connected the text of the session. The
    words the owner is saying now and the answer Jarvia is speaking grow in its last bubble.

    The conversation runs in a worker thread. `next_utterance` blocks that thread until the
    owner sends a line, and `say` only sends a signal, so the Qt objects are touched only in
    the Qt main thread.

    Closing the window or pressing Escape hides it. With `closing_quits`, both end Jarvia
    instead, for a system without a tray, where nothing could open the window again.

    Example:
        window = ConversationWindow("Jarvia")
        window.show()
        question = window.next_utterance()  # in the worker thread
        window.say("It is done.")
    """

    state_changed = Signal(DeskState)
    said_while_hidden = Signal(str)
    quit_requested = Signal()

    _jarvia_line_arrived = Signal(str)
    _owner_awaited = Signal()
    _owner_line_taken = Signal()
    _brain_failure_arrived = Signal()
    _conversation_failure_arrived = Signal(str)
    _heard_line_arrived = Signal(str)
    _note_arrived = Signal(str)
    _listening_started = Signal()
    _listening_ended = Signal()
    _speaking_started = Signal()
    _speaking_ended = Signal()
    _heard_so_far_arrived = Signal(str)
    _sound_level_arrived = Signal(float)
    _mute_buttons_wanted = Signal()
    # The new session name, or None. `object`, because a Qt `str` cannot carry None.
    _connection_changed = Signal(object)
    # The note of `delete_session`, which can be empty.
    _session_deletion_ended = Signal(str)
    # The session name, and its text lines or None. They come from the watch's thread.
    _session_text_arrived = Signal(str, object)

    def __init__(
        self,
        name: str,
        *,
        closing_quits: bool = False,
        waiting_lines: Callable[[], list[str]] | None = None,
        session_cards: Callable[[], list[Card]] | None = None,
        thread_list: Callable[[], list[Thread]] | None = None,
        thread_lines: Callable[[str], list[ThreadLine]] | None = None,
        delete_thread: Callable[[str], None] = lambda title: None,
        renamed_thread: Callable[[str], str | None] = lambda title: None,
        delete_session: Callable[[str], str] = lambda session_name: "",
        connection: Connection | None = None,
        screenshots_folder: Path | None = None,
        session_text: SessionTextSource | None = None,
        brain_settings: BrainSettings | None = None,
        session_models: SessionModels | None = None,
    ) -> None:
        """`waiting_lines` gives the lines above the input line, such as `Waiting for alpha`.

        `session_cards` gives the cards of the left column. `thread_list` gives the threads of
        the right one, in the order of their rows, and `thread_lines` the last lines of the
        thread with a title, the oldest first. Without them, the columns stay hidden.
        `delete_thread` removes the thread with a title for good, when the owner deletes it.
        `renamed_thread` gives the title that a renamed thread has now, or None.
        `delete_session` stops a session and removes its card and thread, when the owner
        deletes its card. It runs in a thread of its own and gives a note to show, or an
        empty text.

        With a `connection`, a click on a card connects the owner to that session, and the
        button `Back to Jarvia` goes back. While connected, the middle shows only the text of
        the session from `session_text`, or without it what went through Jarvia.

        With a `screenshots_folder`, a picture pasted into the input line is saved there and
        waits above the input line until the next line is sent. Without it, a pasted picture
        does nothing.

        With `brain_settings`, the top bar shows a menu for the model of the helper and one for
        its effort. While connected, they show the model of that session, greyed out. With
        `session_models`, they type a choice into a connected session in a terminal.
        """
        super().__init__()
        self._name = name
        self._closing_quits = closing_quits
        self._connected_to: str | None = None
        self._status = DeskStatus()
        self._transcript = Transcript(name)
        self._note = ""
        self._heard_so_far = ""
        self._takes_lines = True
        # None in the queue means the conversation must end.
        self._sent_lines: queue.Queue[str | None] = queue.Queue()

        self.setWindowTitle(name)
        self.resize(*WINDOW_SIZE)
        self.setStyleSheet(style.WINDOW_STYLE_SHEET)
        self._orb = OrbWidget()
        # A session name could look like HTML, and must show as it is.
        self._top_bar_name = _one_line_label("topBarName")
        self._state_word = _one_line_label("stateWord")
        self._view = ChatView()
        self._waiting_lines = waiting_lines
        # A session name could look like HTML, and must show as it is.
        self._waiting_label = _plain_label("waiting")
        self._waiting_label.setVisible(False)
        self._screenshots_folder = screenshots_folder
        self._waiting_screenshots: list[Path] = []
        self._screenshot_row = QWidget()
        self._screenshot_row_layout = QHBoxLayout(self._screenshot_row)
        self._screenshot_row_layout.setContentsMargins(0, 0, 0, 0)
        self._screenshot_row.setVisible(False)
        self._input = PictureInput()
        self._input.returnPressed.connect(self._send_typed_line)
        self._input.picture_pasted.connect(self._keep_screenshot)
        self._mute_voice = _do_nothing
        self._unmute_voice = _do_nothing
        self._mute_listening = _do_nothing
        self._unmute_listening = _do_nothing
        self._voice_mute_button = _hidden_toggle_button(ButtonIcon.VOICE, MUTE_VOICE_BUTTON_TIP)
        self._voice_mute_button.toggled.connect(self._switch_voice)
        self._mic_mute_button = _hidden_toggle_button(ButtonIcon.MICROPHONE, MUTE_MIC_BUTTON_TIP)
        self._mic_mute_button.toggled.connect(self._switch_listening)

        self._session_cards = session_cards
        self._thread_list = thread_list
        self._thread_lines = thread_lines
        self._delete_thread = delete_thread
        self._renamed_thread = renamed_thread
        self._delete_session = delete_session
        self._connection = connection
        self._open_thread: str | None = None
        self._cards_column = SessionCards()
        self._cards_column.session_deleted.connect(self._delete_session_of)
        self._session_deletion_ended.connect(self._show_deleted_session)
        self._happened_column = HappenedFeed()
        self._happened_column.answered.connect(self._send_answer)
        self._happened_column.thread_chosen.connect(self._open_thread_of)
        self._happened_column.thread_closed.connect(self._close_thread)
        self._happened_column.thread_deleted.connect(self._delete_thread_of)
        self._back_button = QPushButton(BACK_BUTTON_TEXT)
        self._back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._top_bar = QWidget()
        top_bar_layout = QHBoxLayout(self._top_bar)
        top_bar_layout.setContentsMargins(0, 0, 0, 0)
        top_bar_layout.addWidget(self._orb)
        top_bar_layout.addWidget(self._top_bar_name)
        top_bar_layout.addWidget(self._state_word)
        top_bar_layout.addStretch(1)
        self._brain_menus = (
            None
            if brain_settings is None
            else BrainMenus(brain_settings, self.show_note, session_models)
        )
        if self._brain_menus is not None:
            top_bar_layout.addWidget(self._brain_menus)
        top_bar_layout.addWidget(self._back_button)
        self._session_text = session_text
        self._session_text_is_missing = False
        self._session_view = ChatView(most_lines=MOST_TEXT_LINES)
        self._session_view.setVisible(False)
        self._session_text_arrived.connect(self._show_session_text)
        if connection is not None:
            self._follow(connection)

        self._show_connected_session_name(None)

        layout = QVBoxLayout()
        layout.addWidget(self._top_bar)
        layout.addWidget(self._view, stretch=1)
        layout.addWidget(self._session_view, stretch=1)
        layout.addWidget(self._waiting_label)
        layout.addWidget(self._screenshot_row)
        input_row = QHBoxLayout()
        at_the_bottom = Qt.AlignmentFlag.AlignBottom
        input_row.addWidget(self._input, stretch=1)
        input_row.addWidget(self._voice_mute_button, alignment=at_the_bottom)
        input_row.addWidget(self._mic_mute_button, alignment=at_the_bottom)
        layout.addLayout(input_row)
        columns = QHBoxLayout(self)
        columns.addWidget(self._cards_column)
        columns.addLayout(layout, stretch=1)
        columns.addWidget(self._happened_column)
        self._input.setFocus()
        self._columns_timer = QTimer(self)
        self._columns_timer.timeout.connect(self.refresh_columns)
        self.refresh_columns()
        self._show_columns_that_fit()
        self._waiting_timer = QTimer(self)
        if waiting_lines is not None:
            self._waiting_timer.timeout.connect(self.refresh_waiting_lines)
            self._waiting_timer.start(WAITING_LINES_REFRESH_MILLISECONDS)
            self.refresh_waiting_lines()

        self._jarvia_line_arrived.connect(self._show_jarvia_line)
        self._owner_awaited.connect(self._wait_for_owner)
        self._owner_line_taken.connect(self._show_thinking)
        self._brain_failure_arrived.connect(self._show_brain_failure)
        self._conversation_failure_arrived.connect(self._stop_taking_lines)
        self._heard_line_arrived.connect(self.send)
        self._note_arrived.connect(self.show_note)
        self._listening_started.connect(self._show_listening)
        self._listening_ended.connect(self._show_listening_ended)
        self._speaking_gap_timer = QTimer(self)
        self._speaking_gap_timer.setSingleShot(True)
        self._speaking_gap_timer.timeout.connect(self._show_speaking_ended)
        self._speaking_started.connect(self._show_speaking)
        self._speaking_ended.connect(self._wait_for_the_next_sentence)
        self._heard_so_far_arrived.connect(self._show_heard_so_far)
        self._sound_level_arrived.connect(self._orb.show_level)
        self._mute_buttons_wanted.connect(self._show_mute_buttons)
        self._refresh()

    @property
    def state(self) -> DeskState:
        return self._status.state

    @property
    def shown_text(self) -> str:
        """The whole conversation as text, also while it is hidden."""
        return "\n".join(self._transcript.lines + self._text_of_what_comes_after_the_talk())

    @property
    def shown_chat_lines(self) -> list[ChatLine]:
        """The lines of the whole talk, also while it is hidden."""
        return self._view.shown_lines

    @property
    def shown_session_lines(self) -> list[ChatLine]:
        """The lines of the connected session in the middle, also while they are hidden."""
        return self._session_view.shown_lines

    @property
    def shows_session_text(self) -> bool:
        return self._session_view.isVisibleTo(self)

    @property
    def session_text_height(self) -> int:
        return self._session_view.height()

    @property
    def whole_talk_height(self) -> int:
        return self._view.height()

    @property
    def shown_parts_of_jarvia(self) -> list[str]:
        """The names of the parts of Jarvia's own talk that are on the screen now."""
        parts = {
            "orb": self._orb,
            "state word": self._state_word,
            "whole talk": self._view,
        }
        return [name for name, widget in parts.items() if widget.isVisibleTo(self)]

    @property
    def shown_state_word(self) -> str:
        """The state word in the top bar, or an empty text when it is hidden."""
        return self._state_word.text() if self._state_word.isVisibleTo(self) else ""

    def shown_top_bar_name(self) -> str:
        """The window's name, or the name of the connected session."""
        return self._top_bar_name.text()

    @property
    def shown_note(self) -> str:
        """The note at the foot of the session list."""
        return self._cards_column.shown_note

    @property
    def shows_whole_talk(self) -> bool:
        return self._view.isVisibleTo(self)

    @property
    def shown_waiting_text(self) -> str:
        """The waiting lines on the screen, or an empty text when the label is hidden."""
        return self._waiting_label.text() if self._waiting_label.isVisibleTo(self) else ""

    @property
    def brain_menus(self) -> BrainMenus | None:
        return self._brain_menus

    @property
    def back_button(self) -> QPushButton:
        return self._back_button

    @property
    def input_line(self) -> PictureInput:
        return self._input

    @property
    def waiting_screenshots(self) -> list[Path]:
        """The files of the pasted pictures that go with the next line."""
        return list(self._waiting_screenshots)

    @property
    def shows_screenshot_row(self) -> bool:
        return self._screenshot_row.isVisibleTo(self)

    @property
    def voice_mute_button(self) -> QPushButton:
        return self._voice_mute_button

    @property
    def mic_mute_button(self) -> QPushButton:
        return self._mic_mute_button

    @property
    def orb(self) -> OrbWidget:
        return self._orb

    @property
    def session_cards_column(self) -> SessionCards:
        return self._cards_column

    @property
    def happened_column(self) -> HappenedFeed:
        return self._happened_column

    @property
    def shows_columns(self) -> bool:
        return self._cards_column.isVisibleTo(self) or self._happened_column.isVisibleTo(self)

    def refresh_columns(self) -> None:
        """Show the cards and threads as they are now. Only in the Qt main thread."""
        if self._session_cards is not None:
            cards = self._session_cards()
            self._cards_column.show_cards(cards)
            asking = [card for card in cards if card.state == CardState.ASKS and card.text != ""]
            self._happened_column.show_question(asking[0] if asking else None)
        self._refresh_threads()
        if self._session_text_is_missing and self._connected_to is not None:
            # The thread grows with each line that goes through Jarvia.
            self._show_what_went_through_jarvia(self._connected_to)

    def refresh_waiting_lines(self) -> None:
        """Show the waiting lines as they are now. Only in the Qt main thread."""
        lines = [] if self._waiting_lines is None else self._waiting_lines()
        self._waiting_label.setText("\n".join(lines))
        self._waiting_label.setVisible(bool(lines))

    def next_utterance(self) -> str | None:
        self._owner_awaited.emit()
        line = self._sent_lines.get()
        if line is not None:
            self._owner_line_taken.emit()
        return line

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """The window shows the text. The mood does not show."""
        self._jarvia_line_arrived.emit(text)

    def report_brain_failure(self) -> None:
        """Can be called from any thread."""
        self._brain_failure_arrived.emit()

    def report_conversation_failure(self, note: str) -> None:
        """The conversation has ended with an error. Can be called from any thread.

        The window then takes no more lines, since nobody would answer them.
        """
        self._conversation_failure_arrived.emit(note)

    def hear(self, text: str) -> None:
        """Send a line that the microphone heard. Can be called from any thread."""
        self._heard_line_arrived.emit(text)

    def report_answering_model(self, model_name: str) -> None:
        """Show the name of the model that really answers. Can be called from any thread."""
        if self._brain_menus is not None:
            self._brain_menus.report_answering_model(model_name)

    def report_note(self, text: str) -> None:
        """Show `text` as the note. Can be called from any thread."""
        self._note_arrived.emit(text)

    def report_listening_started(self) -> None:
        """The microphone records an utterance. Can be called from any thread."""
        self._listening_started.emit()

    def report_listening_ended(self) -> None:
        """Can be called from any thread."""
        self._listening_ended.emit()

    def report_speaking_started(self) -> None:
        """Jarvia's voice is heard now. Can be called from any thread."""
        self._speaking_started.emit()

    def report_speaking_ended(self) -> None:
        """Can be called from any thread."""
        self._speaking_ended.emit()

    def report_heard_so_far(self, text: str) -> None:
        """Show what the owner has said so far. Can be called from any thread."""
        self._heard_so_far_arrived.emit(text)

    def report_sound_level(self, level: float) -> None:
        """Let the orb follow the microphone, from 0.0 to 1.0. Can be called from any thread."""
        self._sound_level_arrived.emit(level)

    def show_mute_buttons(
        self,
        mute_voice: Callable[[], None],
        unmute_voice: Callable[[], None],
        mute_listening: Callable[[], None],
        unmute_listening: Callable[[], None],
    ) -> None:
        """Show the two mute buttons, and call these when the owner presses them.

        Can be called from any thread.
        """
        self._mute_voice = mute_voice
        self._unmute_voice = unmute_voice
        self._mute_listening = mute_listening
        self._unmute_listening = unmute_listening
        self._mute_buttons_wanted.emit()

    def send(self, text: str) -> None:
        """Send a line as if the owner had typed it. Only in the Qt main thread.

        A line sent during an answer waits, so the state changes only once the conversation
        takes the line.
        """
        self._send_line(text, shown_text=text)

    def end_conversation(self) -> None:
        self._sent_lines.put(None)

    def show_note(self, text: str) -> None:
        """Show a line under the conversation that is not part of it."""
        self._note = text
        self._refresh()

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.open()

    def open(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self._input.setFocus()

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()
        if self._closing_quits:
            self.quit_requested.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._status.window_opened()
        self._refresh()
        self.refresh_columns()
        # The files are read again only while the owner can see them.
        self._columns_timer.start(COLUMNS_REFRESH_MILLISECONDS)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._columns_timer.stop()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._show_columns_that_fit()

    def _show_columns_that_fit(self) -> None:
        wide_enough = self.width() >= NARROWEST_WIDTH_WITH_COLUMNS
        self._cards_column.setVisible(wide_enough and self._session_cards is not None)
        feed_has_data = self._session_cards is not None or self._thread_list is not None
        self._happened_column.setVisible(wide_enough and feed_has_data)

    def _follow(self, connection: Connection) -> None:
        self._cards_column.session_chosen.connect(
            lambda session_name: connection.connect(session_name, said_by_owner_in_window=True)
        )
        self._back_button.clicked.connect(lambda: connection.back(said_by_owner_in_window=True))
        # A change can come from the thread that takes the helper's wishes.
        self._connection_changed.connect(self._show_connection)
        connection.on_changed(
            lambda session_name, said_by_owner_in_window: self._connection_changed.emit(
                session_name
            )
        )

    def _show_connection(self, session_name: str | None) -> None:
        self._connected_to = session_name
        self._show_connected_session_name(session_name)
        self._cards_column.show_connected(session_name)
        self._follow_session_text(session_name)
        self._refresh_threads()

    def _show_connected_session_name(self, session_name: str | None) -> None:
        """Show the session in the top bar and its text in the chat, or Jarvia's own talk."""
        is_connected = session_name is not None
        self._top_bar_name.setText(self._name if session_name is None else session_name)
        self._back_button.setVisible(is_connected)
        if self._brain_menus is not None and session_name is None:
            self._brain_menus.show_helper()
        elif self._brain_menus is not None:
            # Unknown until the conversation of the session arrives.
            self._brain_menus.show_session(session_name, None)
        self._view.setVisible(not is_connected)
        self._session_view.setVisible(is_connected)

    def _follow_session_text(self, session_name: str | None) -> None:
        """Let the connected session fill the middle, in place of Jarvia's own talk."""
        if self._session_text is not None:
            self._session_text.stop()
        self._session_text_is_missing = False
        self._session_view.show_lines([])
        if session_name is None:
            return
        if self._session_text is None:
            self._show_session_text(session_name, None)
            return
        self._session_text.start(
            session_name, lambda lines: self._session_text_arrived.emit(session_name, lines)
        )

    def _show_session_text(self, session_name: str, lines: list[SessionTextLine] | None) -> None:
        if session_name != self._connected_to:
            # The owner went back or on to another session before these lines came.
            return
        self._session_text_is_missing = lines is None
        if lines is None:
            self._show_what_went_through_jarvia(session_name)
            return
        if self._brain_menus is not None:
            self._brain_menus.show_session(session_name, newest_answer_of(lines))
        self._session_view.show_lines([_chat_line_of_session(line, session_name) for line in lines])

    def _show_what_went_through_jarvia(self, session_name: str) -> None:
        note = ChatLine(ChatSide.NOTE, "", "", NO_SESSION_TEXT_NOTE.format(name=session_name))
        thread_lines = []
        if self._thread_lines is not None:
            thread_lines = self._thread_lines(session_thread_title(session_name))
        self._session_view.show_lines([note] + [thread_chat_line(line) for line in thread_lines])

    def _open_thread_of(self, title: str) -> None:
        self._open_thread = title
        self._refresh_threads()

    def _close_thread(self) -> None:
        self._open_thread = None
        self._refresh_threads()

    def _delete_thread_of(self, title: str) -> None:
        self._delete_thread(title)
        if self._open_thread == title:
            self._open_thread = None
        self._refresh_threads()

    def _delete_session_of(self, session_name: str) -> None:
        if self._connection is not None and self._connection.connected_to == session_name:
            self._connection.back(said_by_owner_in_window=True)
        # Reading the list of `claude` can take a second, and the window must not freeze.
        threading.Thread(
            target=self._run_delete_session,
            args=(session_name,),
            name="delete-session",
            daemon=True,
        ).start()

    def _run_delete_session(self, session_name: str) -> None:
        try:
            note = self._delete_session(session_name)
        except Exception:
            # The window goes on, and the card stays.
            logger.exception("session_not_deleted")
            note = ""
        self._session_deletion_ended.emit(note)

    def _show_deleted_session(self, note: str) -> None:
        if note:
            self.report_note(note)
        self.refresh_columns()

    def _refresh_threads(self) -> None:
        if self._thread_list is None or self._thread_lines is None:
            return
        if self._open_thread is not None:
            lines = self._thread_lines(self._open_thread)
            new_title = None if lines else self._renamed_thread(self._open_thread)
            if new_title is not None:
                # The tidy pass renamed the open thread, or merged it into another one.
                self._open_thread = new_title
                lines = self._thread_lines(new_title)
            # The thread of the connected session stays open before its first line.
            if lines or self._open_thread == self._connected_thread():
                self._happened_column.show_open_thread(self._open_thread, lines)
                return
            self._open_thread = None
        self._happened_column.show_threads(self._thread_list())

    def _connected_thread(self) -> str | None:
        return None if self._connected_to is None else session_thread_title(self._connected_to)

    def _send_answer(self, session_name: str, answer: str) -> None:
        self.send(answer_line(session_name, answer))

    def _send_typed_line(self) -> None:
        text = self._input.text()
        self._input.clear()
        screenshots = self._waiting_screenshots
        if not screenshots:
            if text.strip():
                self.send(text)
            return
        if not self._takes_lines:
            return
        self._waiting_screenshots = []
        self._show_waiting_screenshots()
        count_text = _screenshot_count(screenshots)
        shown_text = f"{text.strip()} {count_text}" if text.strip() else count_text
        self._send_line(with_screenshots(text, screenshots), shown_text=shown_text)

    def _send_line(self, line: str, *, shown_text: str) -> None:
        """Send `line` to the conversation, and show `shown_text` in its place."""
        if not self._takes_lines:
            return
        self._heard_so_far = ""
        session_name = self._connected_to if is_for_the_connection(line) else None
        self._transcript.add_owner_line(shown_text, session_name)
        self._refresh()
        self._sent_lines.put(line)

    def _keep_screenshot(self, image: QImage) -> None:
        if self._screenshots_folder is None:
            return
        try:
            path = save_screenshot(self._screenshots_folder, image)
        except OSError:
            logger.exception("screenshot_not_saved")
            self.show_note(SCREENSHOT_NOT_SAVED_NOTE)
            return
        self._waiting_screenshots.append(path)
        self._show_waiting_screenshots()

    def _remove_screenshot(self, path: Path) -> None:
        self._waiting_screenshots.remove(path)
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception("screenshot_not_deleted")
        self._show_waiting_screenshots()

    def _show_waiting_screenshots(self) -> None:
        while (item := self._screenshot_row_layout.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for path in self._waiting_screenshots:
            self._screenshot_row_layout.addWidget(self._screenshot_preview(path))
        self._screenshot_row_layout.addStretch(1)
        self._screenshot_row.setVisible(bool(self._waiting_screenshots))

    def _screenshot_preview(self, path: Path) -> QWidget:
        preview = QWidget()
        preview_layout = QHBoxLayout(preview)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        picture = QLabel()
        picture.setPixmap(
            QPixmap(str(path)).scaledToHeight(
                SCREENSHOT_PREVIEW_HEIGHT, Qt.TransformationMode.SmoothTransformation
            )
        )
        remove_button = QPushButton(REMOVE_SCREENSHOT_BUTTON_TEXT)
        remove_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        remove_button.setToolTip(REMOVE_SCREENSHOT_BUTTON_TIP)
        remove_button.setAccessibleName(REMOVE_SCREENSHOT_BUTTON_TIP)
        remove_button.clicked.connect(lambda: self._remove_screenshot(path))
        preview_layout.addWidget(picture)
        preview_layout.addWidget(remove_button, alignment=Qt.AlignmentFlag.AlignTop)
        return preview

    def _show_jarvia_line(self, text: str) -> None:
        self._transcript.add_jarvia_line(text)
        self._status.jarvia_said(window_is_visible=self.isVisible())
        self._refresh()
        if not self.isVisible():
            self.said_while_hidden.emit(notification_text(text))

    def _wait_for_owner(self) -> None:
        self._transcript.close_block()
        self._status.owner_awaited()
        self._refresh()

    def _show_thinking(self) -> None:
        self._status.owner_sent()
        self._refresh()

    def _show_brain_failure(self) -> None:
        self._status.brain_failed()
        self._refresh()

    def _show_heard_so_far(self, text: str) -> None:
        self._heard_so_far = text
        self._refresh()

    def _show_listening(self) -> None:
        # What is left from an utterance that came to nothing.
        self._heard_so_far = ""
        self._status.listening_started()
        self._refresh()

    def _show_listening_ended(self) -> None:
        self._status.listening_ended()
        self._refresh()

    def _show_speaking(self) -> None:
        self._speaking_gap_timer.stop()
        self._status.speaking_started()
        self._refresh()

    def _wait_for_the_next_sentence(self) -> None:
        self._speaking_gap_timer.start(SPEAKING_GAP_MILLISECONDS)

    def _show_speaking_ended(self) -> None:
        self._status.speaking_ended()
        self._refresh()

    def _show_mute_buttons(self) -> None:
        self._voice_mute_button.setVisible(True)
        self._mic_mute_button.setVisible(True)

    def _switch_voice(self, muted: bool) -> None:
        if muted:
            self._mute_voice()
            _show_icon(self._voice_mute_button, ButtonIcon.VOICE_MUTED, VOICE_MUTED_BUTTON_TIP)
        else:
            self._unmute_voice()
            _show_icon(self._voice_mute_button, ButtonIcon.VOICE, MUTE_VOICE_BUTTON_TIP)

    def _switch_listening(self, muted: bool) -> None:
        if muted:
            self._mute_listening()
            _show_icon(self._mic_mute_button, ButtonIcon.MICROPHONE_MUTED, MIC_MUTED_BUTTON_TIP)
        else:
            self._unmute_listening()
            _show_icon(self._mic_mute_button, ButtonIcon.MICROPHONE, MUTE_MIC_BUTTON_TIP)

    def _stop_taking_lines(self, note: str) -> None:
        self._takes_lines = False
        self._input.setEnabled(False)
        self._status.brain_failed()
        self.show_note(note)

    def _refresh(self) -> None:
        self._cards_column.show_note(self._note)
        self._refresh_transcript()
        state = self._status.state
        self._orb.show_state(state)
        self._state_word.setText(STATE_WORDS.get(state, ""))
        self._state_word.setStyleSheet(f"color: {orb_look(state, 0.0, 0.0).colour};")
        self.state_changed.emit(state)

    def _refresh_transcript(self) -> None:
        # Each sentence Jarvia speaks is a line of the transcript already, so the answer grows
        # in one bubble and never shows twice.
        lines = _chat_lines_of(self._transcript.talk_lines)
        if self._heard_so_far:
            lines.append(ChatLine(ChatSide.OWNER_SPEAKING, "", "", f"{self._heard_so_far} …"))
        if self._status.state == DeskState.THINKING:
            lines.append(ChatLine(ChatSide.NOTE, "", "", self._thinking_text()))
        self._view.show_lines(lines)

    def _text_of_what_comes_after_the_talk(self) -> list[str]:
        lines = []
        if self._heard_so_far:
            lines += ["", f"{OWNER_NAME}: {self._heard_so_far} …"]
        if self._status.state == DeskState.THINKING:
            lines += ["", self._thinking_text()]
        return lines

    def _thinking_text(self) -> str:
        return f"{self._name} is thinking …"


def _chat_lines_of(talk_lines: list[TalkLine]) -> list[ChatLine]:
    """One chat line for each line of the owner, and one for each block of Jarvia.

    The sentences of one answer of Jarvia stand in one bubble, one sentence on each line.
    """
    chat_lines: list[ChatLine] = []
    for talk_line in talk_lines:
        continues_an_answer = chat_lines and not talk_line.is_owner and not talk_line.starts_a_block
        if continues_an_answer and chat_lines[-1].side == ChatSide.OTHER:
            answer_so_far = chat_lines[-1]
            chat_lines[-1] = ChatLine(
                ChatSide.OTHER,
                answer_so_far.name,
                answer_so_far.time_text,
                f"{answer_so_far.text}\n{talk_line.text}",
            )
        else:
            chat_lines.append(_chat_line_of(talk_line))
    return chat_lines


def _chat_line_of(talk_line: TalkLine) -> ChatLine:
    side = ChatSide.OWNER if talk_line.is_owner else ChatSide.OTHER
    if not talk_line.starts_a_block:
        return ChatLine(side, "", "", talk_line.text)
    time_text = talk_line.said_at.strftime("%H:%M")
    return ChatLine(side, talk_line.speaker, time_text, talk_line.text)


def _chat_line_of_session(line: SessionTextLine, session_name: str) -> ChatLine:
    side, name = SESSION_TEXT_PLACES[line.kind]
    time_text = "" if line.said_at is None else line.said_at.strftime("%H:%M")
    return ChatLine(side, session_name if name is None else name, time_text, line.text)


def _screenshot_count(screenshots: list[Path]) -> str:
    count = len(screenshots)
    return "(1 screenshot)" if count == 1 else f"({count} screenshots)"


def _do_nothing() -> None:
    pass


def _hidden_toggle_button(icon: ButtonIcon, tip: str) -> QPushButton:
    button = QPushButton()
    button.setCheckable(True)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setIconSize(QSize(BUTTON_ICON_SIZE, BUTTON_ICON_SIZE))
    _show_icon(button, icon, tip)
    button.setVisible(False)
    return button


def _show_icon(button: QPushButton, icon: ButtonIcon, tip: str) -> None:
    button.setIcon(button_icon(icon))
    button.setToolTip(tip)
    button.setAccessibleName(tip)


def _plain_label(object_name: str) -> QLabel:
    label = QLabel()
    label.setObjectName(object_name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _one_line_label(object_name: str) -> QLabel:
    label = QLabel()
    label.setObjectName(object_name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label

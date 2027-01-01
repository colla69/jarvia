"""The text window: the conversation above, one input line below."""

import queue
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QShowEvent
from PySide6.QtWidgets import QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from jarvia.desk.state import OWNER_NAME, DeskState, DeskStatus, Transcript, notification_text

WINDOW_SIZE = (520, 420)
# The waiting lines change by the minute, so a new look every few seconds is enough.
WAITING_LINES_REFRESH_MILLISECONDS = 5000


class ConversationWindow(QWidget):
    """The listener and the speaker of `jarvia run`.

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
    _heard_so_far_arrived = Signal(str)

    def __init__(
        self,
        name: str,
        *,
        closing_quits: bool = False,
        waiting_lines: Callable[[], list[str]] | None = None,
    ) -> None:
        """`waiting_lines` gives the lines above the input line, such as `Waiting for alpha`."""
        super().__init__()
        self._name = name
        self._closing_quits = closing_quits
        self._status = DeskStatus()
        self._transcript = Transcript(name)
        self._note = ""
        self._heard_so_far = ""
        self._takes_lines = True
        # None in the queue means the conversation must end.
        self._sent_lines: queue.Queue[str | None] = queue.Queue()

        self.setWindowTitle(name)
        self.resize(*WINDOW_SIZE)
        self._view = QPlainTextEdit()
        self._view.setReadOnly(True)
        self._view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._input = QLineEdit()
        self._input.returnPressed.connect(self._send_typed_line)
        self._waiting_lines = waiting_lines
        self._waiting_label = QLabel()
        # A session name could look like HTML, and must show as it is.
        self._waiting_label.setTextFormat(Qt.TextFormat.PlainText)
        self._waiting_label.setVisible(False)
        layout = QVBoxLayout(self)
        layout.addWidget(self._view)
        layout.addWidget(self._waiting_label)
        layout.addWidget(self._input)
        self._input.setFocus()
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
        self._heard_so_far_arrived.connect(self._show_heard_so_far)

    @property
    def state(self) -> DeskState:
        return self._status.state

    @property
    def shown_text(self) -> str:
        return self._view.toPlainText()

    @property
    def shown_waiting_text(self) -> str:
        """The waiting lines on the screen, or an empty text when the label is hidden."""
        return self._waiting_label.text() if self._waiting_label.isVisibleTo(self) else ""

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

    def say(self, text: str) -> None:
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

    def report_note(self, text: str) -> None:
        """Show `text` as the note. Can be called from any thread."""
        self._note_arrived.emit(text)

    def report_listening_started(self) -> None:
        """The microphone records an utterance. Can be called from any thread."""
        self._listening_started.emit()

    def report_listening_ended(self) -> None:
        """Can be called from any thread."""
        self._listening_ended.emit()

    def report_heard_so_far(self, text: str) -> None:
        """Show what the owner has said so far. Can be called from any thread."""
        self._heard_so_far_arrived.emit(text)

    def send(self, text: str) -> None:
        """Send a line as if the owner had typed it. Only in the Qt main thread.

        A line sent during an answer waits, so the state changes only once the conversation
        takes the line.
        """
        if not self._takes_lines:
            return
        self._heard_so_far = ""
        self._transcript.add_owner_line(text)
        self._refresh()
        self._sent_lines.put(text)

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

    def _send_typed_line(self) -> None:
        text = self._input.text()
        self._input.clear()
        if text.strip():
            self.send(text)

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

    def _stop_taking_lines(self, note: str) -> None:
        self._takes_lines = False
        self._input.setEnabled(False)
        self._status.brain_failed()
        self.show_note(note)

    def _refresh(self) -> None:
        lines = self._transcript.lines
        if self._heard_so_far:
            lines += ["", f"{OWNER_NAME}: {self._heard_so_far} …"]
        if self._status.state == DeskState.THINKING:
            lines += ["", f"{self._name} is thinking …"]
        if self._note:
            lines += ["", self._note]
        self._view.setPlainText("\n".join(lines))
        scroll_bar = self._view.verticalScrollBar()
        scroll_bar.setValue(scroll_bar.maximum())
        self.state_changed.emit(self._status.state)

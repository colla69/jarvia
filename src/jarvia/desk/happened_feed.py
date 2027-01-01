"""The right column of the window: the question of a session, and the threads of what happened."""

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvia.desk.chat_view import ChatLine, ChatSide, ChatView
from jarvia.desk.link_text import text_without_links
from jarvia.desk.session_cards import plain_label, remove_all_widgets
from jarvia.session_board import Card
from jarvia.threads import LineAuthor, Thread, ThreadLine

COLUMN_WIDTH = 260
COLUMN_TITLE = "WHAT HAPPENED"
ANSWERS = ("yes", "no")
LINES_PER_NOTICE = 2
MOST_THREAD_ROWS = 8
BACK_BUTTON_TEXT = "back"
# Put before the text of a line in an open thread. A notice gets nothing.
AUTHOR_PREFIXES = {
    LineAuthor.NOTICE: "",
    LineAuthor.OWNER: "you: ",
    LineAuthor.JARVIA: "Jarvia: ",
}
# The side and the name of a line of each author in the chat of an open thread.
CHAT_PLACES = {
    LineAuthor.NOTICE: (ChatSide.OTHER, ""),
    LineAuthor.OWNER: (ChatSide.OWNER, "you"),
    LineAuthor.JARVIA: (ChatSide.OTHER, "Jarvia"),
}


class HappenedFeed(QWidget):
    """A question that waits for the owner, with `yes` and `no`, and the threads under it.

    The threads show as rows, or one thread shows open with its lines. A click on an answer
    sends `answered` with the session name and `yes` or `no`. A click on a row sends
    `thread_chosen` with its title, and a click on `back` sends `thread_closed`.

    Example:
        feed = HappenedFeed()
        feed.thread_chosen.connect(print)
        feed.show_question(Card("alpha", CardState.ASKS, "Shall I push?", time.time()))
        feed.show_threads(threads(helper_folder() / "threads"))
    """

    answered = Signal(str, str)
    thread_chosen = Signal(str)
    thread_closed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(COLUMN_WIDTH)
        self._asking_session = ""
        self._thread_titles: list[str] = []
        self._open_thread_title: str | None = None
        self._open_lines: list[str] = []

        self._question_box = QWidget()
        self._question_title = plain_label("questionTitle")
        self._question_text = plain_label("questionText")
        answer_row = QHBoxLayout()
        self._answer_buttons: dict[str, QPushButton] = {}
        for answer in ANSWERS:
            button = QPushButton(answer)
            button.clicked.connect(lambda _checked=False, chosen=answer: self._answer(chosen))
            answer_row.addWidget(button)
            self._answer_buttons[answer] = button
        question_layout = QVBoxLayout(self._question_box)
        question_layout.setContentsMargins(0, 0, 0, 0)
        question_layout.addWidget(self._question_title)
        question_layout.addWidget(self._question_text)
        question_layout.addLayout(answer_row)
        self._question_box.setVisible(False)

        self._rows_box = QWidget()
        rows_box_layout = QVBoxLayout(self._rows_box)
        rows_box_layout.setContentsMargins(0, 0, 0, 0)
        self._row_list = QVBoxLayout()
        rows_box_layout.addLayout(self._row_list)
        rows_box_layout.addStretch(1)

        self._open_box = QWidget()
        self._open_title_label = plain_label("openThreadTitle")
        self._back_button = QPushButton(BACK_BUTTON_TEXT)
        self._back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._back_button.clicked.connect(self.thread_closed.emit)
        self._open_lines_view = ChatView()
        self._open_lines_view.setObjectName("openThreadLines")
        open_header = QHBoxLayout()
        open_header.addWidget(self._open_title_label, stretch=1)
        open_header.addWidget(self._back_button)
        open_layout = QVBoxLayout(self._open_box)
        open_layout.setContentsMargins(0, 0, 0, 0)
        open_layout.addLayout(open_header)
        open_layout.addWidget(self._open_lines_view, stretch=1)
        self._open_box.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(plain_label("columnTitle", COLUMN_TITLE))
        layout.addWidget(self._question_box)
        layout.addWidget(self._rows_box, stretch=1)
        layout.addWidget(self._open_box, stretch=1)

    @property
    def shown_thread_titles(self) -> list[str]:
        """The titles of the rows, or nothing while a thread is open."""
        return [] if self._open_thread_title is not None else list(self._thread_titles)

    @property
    def open_thread_title(self) -> str | None:
        return self._open_thread_title

    @property
    def shown_open_lines(self) -> list[str]:
        return list(self._open_lines) if self._open_thread_title is not None else []

    @property
    def shows_question(self) -> bool:
        return self._question_box.isVisibleTo(self)

    @property
    def back_button(self) -> QPushButton:
        return self._back_button

    def answer_button(self, answer: str) -> QPushButton:
        return self._answer_buttons[answer]

    def show_threads(self, threads: list[Thread]) -> None:
        """Show a row for each of the first threads, in the order given."""
        self._open_thread_title = None
        self._open_lines = []
        self._open_box.setVisible(False)
        self._rows_box.setVisible(True)
        remove_all_widgets(self._row_list)
        shown = threads[:MOST_THREAD_ROWS]
        self._thread_titles = [thread.title for thread in shown]
        for thread in shown:
            self._row_list.addWidget(_ThreadRow(thread, self.thread_chosen.emit))

    def show_open_thread(self, title: str, lines: list[ThreadLine]) -> None:
        """Show this thread in place of the rows, with its lines given the oldest first."""
        shown_lines = [_open_line_text(line) for line in lines]
        if title == self._open_thread_title and shown_lines == self._open_lines:
            # The same again, so the owner keeps the place they scrolled to.
            return
        self._open_thread_title = title
        self._open_lines = shown_lines
        self._rows_box.setVisible(False)
        self._open_box.setVisible(True)
        self._open_title_label.setText(title)
        self._open_lines_view.show_lines([_open_chat_line(line) for line in lines])

    def show_question(self, card: Card | None) -> None:
        """Show the question of this card with the answers, or hide them without a card."""
        if card is None:
            self._asking_session = ""
            self._question_box.setVisible(False)
            return
        self._asking_session = card.session_name
        self._question_title.setText(f"{card.session_name} asks:")
        self._question_text.setText(card.text)
        self._question_box.setVisible(True)

    def _answer(self, answer: str) -> None:
        if self._asking_session:
            self.answered.emit(self._asking_session, answer)


class _ThreadRow(QFrame):
    def __init__(self, thread: Thread, on_click: Callable[[str], None]) -> None:
        super().__init__()
        self.setObjectName("threadRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title = thread.title
        self._on_click = on_click
        layout = QVBoxLayout(self)
        layout.addWidget(plain_label("threadTitle", thread.title))
        newest = thread.newest_line
        newest_text = f"{newest.said_at.strftime('%H:%M')} {text_without_links(newest.text)}"
        layout.addWidget(_at_most_two_lines(plain_label("threadLine", newest_text)))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_click(self._title)
            return
        super().mousePressEvent(event)


def _open_line_text(line: ThreadLine) -> str:
    return f"{line.said_at.strftime('%H:%M')} {AUTHOR_PREFIXES[line.author]}{line.text}"


def _open_chat_line(line: ThreadLine) -> ChatLine:
    side, name = CHAT_PLACES[line.author]
    return ChatLine(side, name, line.said_at.strftime("%H:%M"), line.text)


def _at_most_two_lines(label: QLabel) -> QLabel:
    # At the top, so the height cuts off the lines after the second, not half of the first.
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setMaximumHeight(label.fontMetrics().lineSpacing() * LINES_PER_NOTICE)
    return label

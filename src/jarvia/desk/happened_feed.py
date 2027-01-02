"""The right column of the window: the question of a session, and the threads of what happened."""

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvia.desk.button_icons import ButtonIcon, button_icon
from jarvia.desk.chat_view import ChatLine, ChatSide, ChatView
from jarvia.desk.link_text import text_without_links
from jarvia.desk.session_cards import (
    ANSWERS,
    DELETE_ICON_SIZE,
    YES_ANSWER,
    plain_label,
    remove_all_widgets,
)
from jarvia.session_board import Card
from jarvia.threads import LineAuthor, Thread, ThreadLine

COLUMN_WIDTH = 260
COLUMN_TITLE = "WHAT HAPPENED"
DELETE_BUTTON_TIP = "Delete this thread"
DELETE_QUESTION = "Delete?"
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
    `thread_chosen` with its title, and a click on `back` sends `thread_closed`. A row and the
    open thread have a bin button. It asks `Delete?` first, and `yes` sends `thread_deleted`
    with the title.

    Example:
        feed = HappenedFeed()
        feed.thread_chosen.connect(print)
        feed.show_question(Card("alpha", CardState.ASKS, "Shall I push?", time.time()))
        feed.show_threads(threads(helper_folder() / "threads"))
    """

    answered = Signal(str, str)
    thread_chosen = Signal(str)
    thread_closed = Signal()
    thread_deleted = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(COLUMN_WIDTH)
        self._asking_session = ""
        self._thread_titles: list[str] = []
        self._shown_threads: list[Thread] = []
        self._open_thread_title: str | None = None
        self._open_lines: list[str] = []
        # The thread whose `Delete?` waits for an answer. The rows and the open thread are built
        # again every few seconds, and show the question again from this.
        self._title_to_delete: str | None = None
        self._row_delete_controls: dict[str, _DeleteControl] = {}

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
        self._open_delete_control = _DeleteControl(self._ask_to_delete, self._answer_to_delete)
        open_header = QHBoxLayout()
        open_header.addWidget(self._open_title_label, stretch=1)
        open_header.addWidget(self._open_delete_control)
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

    @property
    def title_to_delete(self) -> str | None:
        return self._title_to_delete

    def answer_button(self, answer: str) -> QPushButton:
        return self._answer_buttons[answer]

    def delete_button(self, title: str) -> QPushButton:
        """The bin button of the row with this title, or of the open thread with it."""
        return self._delete_control_of(title).delete_button

    def delete_answer_button(self, title: str, answer: str) -> QPushButton:
        """The button `yes` or `no` under `Delete?` of the thread with this title."""
        return self._delete_control_of(title).answer_button(answer)

    def show_threads(self, threads: list[Thread]) -> None:
        """Show a row for each of the first threads, in the order given."""
        if self._title_to_delete not in [thread.title for thread in threads]:
            self._title_to_delete = None
        shown = threads[:MOST_THREAD_ROWS]
        if self._open_thread_title is None and shown == self._shown_threads:
            # The same rows again are built anew only when something in them changed.
            self._show_the_delete_question()
            return
        self._shown_threads = list(shown)
        self._open_thread_title = None
        self._open_lines = []
        self._open_box.setVisible(False)
        self._rows_box.setVisible(True)
        remove_all_widgets(self._row_list)
        self._thread_titles = [thread.title for thread in shown]
        self._row_delete_controls = {}
        for thread in shown:
            delete_control = _DeleteControl(self._ask_to_delete, self._answer_to_delete)
            delete_control.title = thread.title
            self._row_delete_controls[thread.title] = delete_control
            self._row_list.addWidget(_ThreadRow(thread, self.thread_chosen.emit, delete_control))
        self._show_the_delete_question()

    def show_open_thread(self, title: str, lines: list[ThreadLine]) -> None:
        """Show this thread in place of the rows, with its lines given the oldest first."""
        if self._title_to_delete not in (None, title):
            # Another thread opens, so the question of the one before goes.
            self._title_to_delete = None
        self._open_delete_control.title = title
        self._show_the_delete_question()
        shown_lines = [_open_line_text(line) for line in lines]
        if title == self._open_thread_title and shown_lines == self._open_lines:
            # The same again, so the owner keeps the place they scrolled to.
            return
        self._open_thread_title = title
        self._open_lines = shown_lines
        self._rows_box.setVisible(False)
        self._open_box.setVisible(True)
        self._open_title_label.setText(title)
        self._open_lines_view.show_lines([thread_chat_line(line) for line in lines])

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

    def _ask_to_delete(self, title: str) -> None:
        self._title_to_delete = title
        self._show_the_delete_question()

    def _answer_to_delete(self, title: str, answer: str) -> None:
        self._title_to_delete = None
        self._show_the_delete_question()
        if answer == YES_ANSWER:
            self.thread_deleted.emit(title)

    def _show_the_delete_question(self) -> None:
        for delete_control in [*self._row_delete_controls.values(), self._open_delete_control]:
            delete_control.show_question(delete_control.title == self._title_to_delete)

    def _delete_control_of(self, title: str) -> "_DeleteControl":
        if title == self._open_thread_title:
            return self._open_delete_control
        return self._row_delete_controls[title]


class _DeleteControl(QWidget):
    """The bin button of one thread, or in its place `Delete?` with `yes` and `no`."""

    def __init__(
        self, on_ask: Callable[[str], None], on_answer: Callable[[str, str], None]
    ) -> None:
        super().__init__()
        self.title = ""
        self.delete_button = QPushButton()
        self.delete_button.setObjectName("deleteThread")
        self.delete_button.setIcon(button_icon(ButtonIcon.DELETE))
        self.delete_button.setIconSize(QSize(DELETE_ICON_SIZE, DELETE_ICON_SIZE))
        self.delete_button.setToolTip(DELETE_BUTTON_TIP)
        self.delete_button.setAccessibleName(DELETE_BUTTON_TIP)
        self.delete_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.delete_button.clicked.connect(lambda _checked=False: on_ask(self.title))
        self._question_label = plain_label("deleteQuestion", DELETE_QUESTION)
        self._question_label.setWordWrap(False)
        self._answer_buttons: dict[str, QPushButton] = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.delete_button)
        layout.addWidget(self._question_label)
        for answer in ANSWERS:
            button = QPushButton(answer)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(
                lambda _checked=False, chosen=answer: on_answer(self.title, chosen)
            )
            layout.addWidget(button)
            self._answer_buttons[answer] = button
        self.show_question(False)

    def answer_button(self, answer: str) -> QPushButton:
        return self._answer_buttons[answer]

    def show_question(self, asks: bool) -> None:
        self.delete_button.setVisible(not asks)
        self._question_label.setVisible(asks)
        for button in self._answer_buttons.values():
            button.setVisible(asks)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Taken here, so a click beside the buttons does not open the thread of the row.
        event.accept()


class _ThreadRow(QFrame):
    def __init__(
        self, thread: Thread, on_click: Callable[[str], None], delete_control: _DeleteControl
    ) -> None:
        super().__init__()
        self.setObjectName("threadRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title = thread.title
        self._on_click = on_click
        layout = QVBoxLayout(self)
        title_line = QHBoxLayout()
        title_line.addWidget(plain_label("threadTitle", thread.title), stretch=1)
        title_line.addWidget(delete_control)
        layout.addLayout(title_line)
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


def thread_chat_line(line: ThreadLine) -> ChatLine:
    """The line of a thread as the open thread shows it."""
    side, name = CHAT_PLACES[line.author]
    return ChatLine(side, name, line.said_at.strftime("%H:%M"), line.text)


def _at_most_two_lines(label: QLabel) -> QLabel:
    # At the top, so the height cuts off the lines after the second, not half of the first.
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setMaximumHeight(label.fontMetrics().lineSpacing() * LINES_PER_NOTICE)
    return label

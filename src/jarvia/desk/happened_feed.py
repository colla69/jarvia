"""The right column of the window: the question of a session, and the last notices."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from jarvia.desk.session_cards import plain_label, remove_all_widgets
from jarvia.notice_history import PastNotice
from jarvia.session_board import Card

COLUMN_WIDTH = 260
COLUMN_TITLE = "WHAT HAPPENED"
ANSWERS = ("yes", "no")
LINES_PER_NOTICE = 2


class HappenedFeed(QWidget):
    """A question that waits for the owner, with `yes` and `no`, and the notices under it.

    A click on an answer sends `answered` with the session name and `yes` or `no`.

    Example:
        feed = HappenedFeed()
        feed.answered.connect(lambda name, answer: print(name, answer))
        feed.show_question(Card("alpha", CardState.ASKS, "Shall I push?", time.time()))
        feed.show_notices(recent_notices(helper_folder() / "notices.log", 8))
    """

    answered = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(COLUMN_WIDTH)
        self._asking_session = ""
        self._notice_lines: list[str] = []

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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(plain_label("columnTitle", COLUMN_TITLE))
        layout.addWidget(self._question_box)
        self._notice_list = QVBoxLayout()
        layout.addLayout(self._notice_list)
        layout.addStretch(1)

    @property
    def shown_notice_lines(self) -> list[str]:
        return list(self._notice_lines)

    @property
    def shows_question(self) -> bool:
        return self._question_box.isVisibleTo(self)

    def answer_button(self, answer: str) -> QPushButton:
        return self._answer_buttons[answer]

    def show_notices(self, notices: list[PastNotice]) -> None:
        """Show these notices in the order given, which is the newest first."""
        remove_all_widgets(self._notice_list)
        self._notice_lines = [
            f"{notice.said_at.strftime('%H:%M')} {notice.text}" for notice in notices
        ]
        for line in self._notice_lines:
            self._notice_list.addWidget(_at_most_two_lines(plain_label("notice", line)))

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


def _at_most_two_lines(label: QLabel) -> QLabel:
    # At the top, so the height cuts off the lines after the second, not half of the first.
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setMaximumHeight(label.fontMetrics().lineSpacing() * LINES_PER_NOTICE)
    return label

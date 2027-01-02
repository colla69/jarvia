"""The left column of the window: one card for each session on the board."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from jarvia.desk import style
from jarvia.desk.button_icons import ButtonIcon, button_icon
from jarvia.desk.card_text import small_line
from jarvia.session_board import Card, CardState

COLUMN_WIDTH = 220
COLUMN_TITLE = "SESSIONS"
NO_SESSIONS_LINE = "No sessions yet."
DELETE_SESSION_TIP = "Stop and delete this session"
DELETE_SESSION_QUESTION = "Stop and delete?"
# The thread column asks with the same answers and shows the bin at the same size.
ANSWERS = ("yes", "no")
YES_ANSWER = ANSWERS[0]
DELETE_ICON_SIZE = 14
DOT = "●"
DOT_COLOURS = {
    CardState.WORKING: style.CARD_WORKING,
    CardState.ASKS: style.CARD_ASKS,
    CardState.DONE: style.CARD_DONE,
    CardState.IDLE: style.CARD_IDLE,
}


class SessionCards(QWidget):
    """The cards of the board, in the board's order.

    A click on a card sends `session_chosen` with the session name. The bin button of a card
    asks `Stop and delete?`, and `yes` sends `session_deleted` with the session name.

    Example:
        column = SessionCards()
        column.session_chosen.connect(print)
        column.session_deleted.connect(print)
        column.show_cards(cards(helper_folder() / "board"))
    """

    session_chosen = Signal(str)
    session_deleted = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(COLUMN_WIDTH)
        self._cards: list[Card] = []
        self._card_widgets: dict[str, _SessionCard] = {}
        self._connected_name: str | None = None
        self._name_to_delete: str | None = None
        self._shown_look: _CardsLook | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(plain_label("columnTitle", COLUMN_TITLE))
        self._empty_line = plain_label("emptyLine", NO_SESSIONS_LINE)
        layout.addWidget(self._empty_line)
        self._card_list = QVBoxLayout()
        layout.addLayout(self._card_list)
        layout.addStretch(1)
        # Below the stretch, so that the note stands at the bottom edge of the column.
        self._note_label = plain_label("note")
        self._note_label.setVisible(False)
        layout.addWidget(self._note_label)

    @property
    def shown_card_names(self) -> list[str]:
        return [card.session_name for card in self._cards]

    @property
    def connected_card_name(self) -> str | None:
        """The name on the card with the teal border, or None when no card has it."""
        names = self.shown_card_names
        return self._connected_name if self._connected_name in names else None

    @property
    def name_to_delete(self) -> str | None:
        """The session whose card asks `Stop and delete?`, or None."""
        return self._name_to_delete

    def delete_button(self, session_name: str) -> QPushButton:
        return self._card_widgets[session_name].delete_button

    def delete_answer_button(self, session_name: str, answer: str) -> QPushButton:
        return self._card_widgets[session_name].answer_buttons[answer]

    @property
    def shows_empty_line(self) -> bool:
        return self._empty_line.isVisibleTo(self)

    @property
    def shown_note(self) -> str:
        return self._note_label.text()

    def show_note(self, text: str) -> None:
        """Show `text` at the foot of the column. An empty text hides the note."""
        self._note_label.setText(text)
        self._note_label.setVisible(bool(text))

    def show_cards(self, cards: list[Card]) -> None:
        names = [card.session_name for card in cards]
        if self._name_to_delete not in names:
            self._name_to_delete = None
        now = time.time()
        looks = _CardsLook(
            cards=tuple(cards),
            small_lines=tuple(small_line(card, now) for card in cards),
            connected_name=self._connected_name,
            name_to_delete=self._name_to_delete,
        )
        if looks == self._shown_look:
            # Built anew only when something on the cards changed.
            return
        self._shown_look = looks
        remove_all_widgets(self._card_list)
        self._card_widgets = {}
        for card in cards:
            card_widget = _SessionCard(
                card,
                now,
                is_connected=card.session_name == self._connected_name,
                asks_to_delete=card.session_name == self._name_to_delete,
                on_click=self.session_chosen.emit,
                on_ask_to_delete=self._ask_to_delete,
                on_answer=self._take_delete_answer,
            )
            self._card_list.addWidget(card_widget)
            self._card_widgets[card.session_name] = card_widget
        self._cards = list(cards)
        self._empty_line.setVisible(not cards)

    def show_connected(self, session_name: str | None) -> None:
        """Give the card of this session a teal border. None takes the border away."""
        self._connected_name = session_name
        self.show_cards(self._cards)

    def _ask_to_delete(self, session_name: str) -> None:
        self._name_to_delete = session_name
        self.show_cards(self._cards)

    def _take_delete_answer(self, session_name: str, answer: str) -> None:
        self._name_to_delete = None
        self.show_cards(self._cards)
        if answer == YES_ANSWER:
            self.session_deleted.emit(session_name)


@dataclass(frozen=True)
class _CardsLook:
    """All that the cards show, to tell whether a refresh changes them."""

    cards: tuple[Card, ...]
    small_lines: tuple[str, ...]
    connected_name: str | None
    name_to_delete: str | None


class _SessionCard(QFrame):
    def __init__(
        self,
        card: Card,
        now: float,
        *,
        is_connected: bool,
        asks_to_delete: bool,
        on_click: Callable[[str], None],
        on_ask_to_delete: Callable[[str], None],
        on_answer: Callable[[str, str], None],
    ) -> None:
        super().__init__()
        self.setObjectName("sessionCard")
        # The style sheet gives a card that asks an amber border, and the connected one a teal
        # border, which wins.
        self.setProperty("asks", card.state == CardState.ASKS)
        self.setProperty("connected", is_connected)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._session_name = card.session_name
        self._on_click = on_click

        dot = plain_label("cardDot", DOT)
        dot.setStyleSheet(f"color: {DOT_COLOURS[card.state]};")
        dot.setWordWrap(False)
        self.delete_button = _delete_button()
        self.delete_button.clicked.connect(
            lambda _checked=False: on_ask_to_delete(self._session_name)
        )
        name_row = QHBoxLayout()
        name_row.addWidget(dot)
        name_row.addWidget(plain_label("cardName", card.session_name), stretch=1)
        name_row.addWidget(self.delete_button)
        layout = QVBoxLayout(self)
        layout.addLayout(name_row)
        self.answer_buttons: dict[str, QPushButton] = {}
        if asks_to_delete:
            layout.addWidget(self._question_row(on_answer))
            return
        line = small_line(card, now)
        if line:
            layout.addWidget(plain_label("cardLine", line))

    def _question_row(self, on_answer: Callable[[str, str], None]) -> QWidget:
        row = _ClickCatcher()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        question = plain_label("deleteQuestion", DELETE_SESSION_QUESTION)
        question.setWordWrap(False)
        row_layout.addWidget(question)
        for answer in ANSWERS:
            button = QPushButton(answer)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(
                lambda _checked=False, chosen=answer: on_answer(self._session_name, chosen)
            )
            row_layout.addWidget(button)
            self.answer_buttons[answer] = button
        row_layout.addStretch(1)
        return row

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_click(self._session_name)
            return
        super().mousePressEvent(event)


class _ClickCatcher(QWidget):
    """Takes a click beside its buttons, so that it does not connect to the session."""

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.accept()


def _delete_button() -> QPushButton:
    # The same look as the bin of a thread.
    button = QPushButton()
    button.setObjectName("deleteThread")
    button.setIcon(button_icon(ButtonIcon.DELETE))
    button.setIconSize(QSize(DELETE_ICON_SIZE, DELETE_ICON_SIZE))
    button.setToolTip(DELETE_SESSION_TIP)
    button.setAccessibleName(DELETE_SESSION_TIP)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return button


def plain_label(object_name: str, text: str = "") -> QLabel:
    """A label that shows its text as it is, never as HTML."""
    label = QLabel(text)
    label.setObjectName(object_name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def remove_all_widgets(layout: QVBoxLayout) -> None:
    while (item := layout.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None:
            # Hidden now, since Qt deletes it only on its next turn.
            widget.hide()
            widget.deleteLater()

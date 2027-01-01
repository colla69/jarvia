"""The left column of the window: one card for each session on the board."""

import time
from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from jarvia.desk import style
from jarvia.desk.card_text import small_line
from jarvia.session_board import Card, CardState

COLUMN_WIDTH = 220
COLUMN_TITLE = "SESSIONS"
NO_SESSIONS_LINE = "No sessions yet."
DOT = "●"
DOT_COLOURS = {
    CardState.WORKING: style.CARD_WORKING,
    CardState.ASKS: style.CARD_ASKS,
    CardState.DONE: style.CARD_DONE,
    CardState.IDLE: style.CARD_IDLE,
}


class SessionCards(QWidget):
    """The cards of the board, in the board's order.

    A click on a card sends `session_chosen` with the session name.

    Example:
        column = SessionCards()
        column.session_chosen.connect(print)
        column.show_cards(cards(helper_folder() / "board"))
    """

    session_chosen = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(COLUMN_WIDTH)
        self._cards: list[Card] = []
        self._connected_name: str | None = None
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
        remove_all_widgets(self._card_list)
        now = time.time()
        for card in cards:
            is_connected = card.session_name == self._connected_name
            self._card_list.addWidget(
                _SessionCard(card, now, is_connected, self.session_chosen.emit)
            )
        self._cards = list(cards)
        self._empty_line.setVisible(not cards)

    def show_connected(self, session_name: str | None) -> None:
        """Give the card of this session a teal border. None takes the border away."""
        self._connected_name = session_name
        self.show_cards(self._cards)


class _SessionCard(QFrame):
    def __init__(
        self, card: Card, now: float, is_connected: bool, on_click: Callable[[str], None]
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
        name_row = QHBoxLayout()
        name_row.addWidget(dot)
        name_row.addWidget(plain_label("cardName", card.session_name), stretch=1)
        layout = QVBoxLayout(self)
        layout.addLayout(name_row)
        line = small_line(card, now)
        if line:
            layout.addWidget(plain_label("cardLine", line))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_click(self._session_name)
            return
        super().mousePressEvent(event)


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

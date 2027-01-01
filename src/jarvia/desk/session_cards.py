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
        self._card_names: list[str] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(plain_label("columnTitle", COLUMN_TITLE))
        self._empty_line = plain_label("emptyLine", NO_SESSIONS_LINE)
        layout.addWidget(self._empty_line)
        self._card_list = QVBoxLayout()
        layout.addLayout(self._card_list)
        layout.addStretch(1)

    @property
    def shown_card_names(self) -> list[str]:
        return list(self._card_names)

    @property
    def shows_empty_line(self) -> bool:
        return self._empty_line.isVisibleTo(self)

    def show_cards(self, cards: list[Card]) -> None:
        remove_all_widgets(self._card_list)
        now = time.time()
        for card in cards:
            self._card_list.addWidget(_SessionCard(card, now, self.session_chosen.emit))
        self._card_names = [card.session_name for card in cards]
        self._empty_line.setVisible(not cards)


class _SessionCard(QFrame):
    def __init__(self, card: Card, now: float, on_click: Callable[[str], None]) -> None:
        super().__init__()
        self.setObjectName("sessionCard")
        # The style sheet gives a card that asks an amber border.
        self.setProperty("asks", card.state == CardState.ASKS)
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

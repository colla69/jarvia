"""The tray icon: a circle with the letter J, in one colour per state, and a menu."""

from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from jarvia.desk import style
from jarvia.desk.state import STATE_DESCRIPTIONS, DeskState

ICON_SIZE = 64
STATE_COLOURS = {
    DeskState.IDLE: style.TRAY_IDLE,
    DeskState.THINKING: style.TRAY_THINKING,
    DeskState.SPEAKING: style.TRAY_SPEAKING,
    DeskState.LISTENING: style.TRAY_LISTENING,
    DeskState.UNREAD: style.TRAY_UNREAD,
    DeskState.FAILED: style.TRAY_FAILED,
}
MISSED_QUESTION = "What did I miss?"


class DeskTray:
    """The tray icon of `jarvia run`. Each action is a function that the app hands in.

    Example:
        tray = DeskTray("Jarvia", toggle_window=..., open_window=..., ask=...,
                        open_helper_folder=..., quit_jarvia=...)
        tray.show_state(DeskState.THINKING)
    """

    def __init__(
        self,
        name: str,
        *,
        toggle_window: Callable[[], None],
        open_window: Callable[[], None],
        ask: Callable[[str], None],
        open_helper_folder: Callable[[], None],
        quit_jarvia: Callable[[], None],
    ) -> None:
        self._name = name
        self._icon = QSystemTrayIcon()
        self._menu = QMenu()
        self._menu.addAction("Open", open_window)
        self._menu.addAction(MISSED_QUESTION, lambda: ask(MISSED_QUESTION))
        self._menu.addAction("Open the helper folder", open_helper_folder)
        self._menu.addSeparator()
        self._menu.addAction("Quit", quit_jarvia)
        self._icon.setContextMenu(self._menu)
        self._icon.activated.connect(lambda reason: _toggle_on_left_click(reason, toggle_window))
        self.show_state(DeskState.IDLE)
        self._icon.show()

    def show_state(self, state: DeskState) -> None:
        self._icon.setIcon(state_icon(state))
        self._icon.setToolTip(f"{self._name}: {STATE_DESCRIPTIONS[state]}")

    def notify(self, text: str) -> None:
        self._icon.showMessage(self._name, text)

    def hide(self) -> None:
        self._icon.hide()


def state_icon(state: DeskState) -> QIcon:
    pixmap = QPixmap(ICON_SIZE, ICON_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(STATE_COLOURS[state]))
    painter.drawEllipse(2, 2, ICON_SIZE - 4, ICON_SIZE - 4)
    font = QFont()
    font.setBold(True)
    font.setPixelSize(ICON_SIZE * 5 // 8)
    painter.setFont(font)
    painter.setPen(QColor(style.TRAY_LETTER))
    painter.drawText(QRectF(0, 0, ICON_SIZE, ICON_SIZE), Qt.AlignmentFlag.AlignCenter, "J")
    painter.end()
    return QIcon(pixmap)


def _toggle_on_left_click(
    reason: QSystemTrayIcon.ActivationReason, toggle_window: Callable[[], None]
) -> None:
    if reason == QSystemTrayIcon.ActivationReason.Trigger:
        toggle_window()

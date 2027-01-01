"""The orb in the middle of the window, which shows what Jarvia does."""

import time

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRadialGradient,
    QShowEvent,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from jarvia.desk.orb_motion import OrbLook, orb_look
from jarvia.desk.state import DeskState

FRAME_MILLISECONDS = 33
ORB_HEIGHT_PIXELS = 160
# Parts of the shorter side of the widget, so that the largest ring still fits.
ORB_RADIUS_SHARE = 0.2
RING_RADIUS_OF_ORB = 1.75
GLOW_RADIUS_OF_ORB = 2.2
RING_WIDTH_PIXELS = 3


class OrbWidget(QWidget):
    """A filled circle with a soft glow and one ring, painted from `orb_look`.

    The orb repaints itself about thirty times a second, but only while it is visible and its
    state moves. A click sends `clicked`. Only in the Qt main thread.

    Example:
        orb = OrbWidget()
        orb.show_state(DeskState.LISTENING)
        orb.show_level(0.5)
    """

    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._state = DeskState.IDLE
        self._level = 0.0
        self._size_share = 1.0
        self.setMinimumWidth(ORB_HEIGHT_PIXELS)
        self.setFixedHeight(ORB_HEIGHT_PIXELS)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._frame_timer = QTimer(self)
        self._frame_timer.setInterval(FRAME_MILLISECONDS)
        self._frame_timer.timeout.connect(self.update)

    @property
    def is_moving(self) -> bool:
        """True while the orb repaints itself on its own."""
        return self._frame_timer.isActive()

    @property
    def shown_level(self) -> float:
        return self._level

    def show_state(self, state: DeskState) -> None:
        self._state = state
        self._run_the_timer_only_when_needed()
        self.update()

    def show_level(self, level: float) -> None:
        """Show the loudness of the microphone, from 0.0 to 1.0."""
        self._level = level

    @property
    def size_share(self) -> float:
        return self._size_share

    def show_size_share(self, share: float) -> None:
        """Paint the orb at this share of its full size, such as 0.5 for half."""
        self._size_share = share
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            return
        super().mousePressEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._run_the_timer_only_when_needed()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._run_the_timer_only_when_needed()

    def paintEvent(self, event: QPaintEvent) -> None:
        look = self._look_now()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre = QPointF(self.width() / 2, self.height() / 2)
        orb_radius = min(self.width(), self.height()) * ORB_RADIUS_SHARE * self._size_share
        _paint_glow(painter, centre, orb_radius, look)
        _paint_orb(painter, centre, orb_radius, look)
        _paint_ring(painter, centre, orb_radius, look)
        painter.end()

    def _look_now(self) -> OrbLook:
        return orb_look(self._state, self._level, time.monotonic())

    def _run_the_timer_only_when_needed(self) -> None:
        must_move = self.isVisible() and self._look_now().is_moving
        if must_move and not self._frame_timer.isActive():
            self._frame_timer.start()
        elif not must_move:
            self._frame_timer.stop()


def _colour(look: OrbLook, opacity: float) -> QColor:
    colour = QColor(look.colour)
    colour.setAlphaF(opacity * look.brightness)
    return colour


def _paint_glow(painter: QPainter, centre: QPointF, orb_radius: float, look: OrbLook) -> None:
    glow_radius = orb_radius * GLOW_RADIUS_OF_ORB
    gradient = QRadialGradient(centre, glow_radius)
    gradient.setColorAt(0.0, _colour(look, 0.35))
    gradient.setColorAt(1.0, _colour(look, 0.0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawEllipse(centre, glow_radius, glow_radius)


def _paint_orb(painter: QPainter, centre: QPointF, orb_radius: float, look: OrbLook) -> None:
    gradient = QRadialGradient(centre, orb_radius)
    gradient.setColorAt(0.0, _colour(look, 0.95))
    gradient.setColorAt(1.0, _colour(look, 0.55))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawEllipse(centre, orb_radius, orb_radius)


def _paint_ring(painter: QPainter, centre: QPointF, orb_radius: float, look: OrbLook) -> None:
    ring_radius = orb_radius * RING_RADIUS_OF_ORB * look.ring_scale
    pen = QPen(_colour(look, 0.8), RING_WIDTH_PIXELS)
    if look.ring_is_dashed:
        pen.setStyle(Qt.PenStyle.DashLine)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.save()
    painter.translate(centre)
    painter.rotate(look.turn_degrees)
    painter.drawEllipse(QPointF(0, 0), ring_radius, ring_radius)
    painter.restore()

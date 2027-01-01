"""The icons of the buttons beside the input line and of the delete button, painted in code.

They ship no image file and use no icon theme of the system, so they look the same on Linux
and macOS.
"""

from enum import Enum
from functools import cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from jarvia.desk import style

BUTTON_ICON_SIZE = 18
# Painted at twice the size, so that the icon stays sharp on a dense screen.
_PIXEL_RATIO = 2
_LINE_WIDTH = 1.5


class ButtonIcon(Enum):
    WHOLE_TALK = "whole talk"
    VOICE = "voice"
    VOICE_MUTED = "voice muted"
    MICROPHONE = "microphone"
    MICROPHONE_MUTED = "microphone muted"
    DELETE_THREAD = "delete thread"


# Painted once per icon, so that a button shows the same icon again after a second press.
@cache
def button_icon(icon: ButtonIcon) -> QIcon:
    pixmap = QPixmap(BUTTON_ICON_SIZE * _PIXEL_RATIO, BUTTON_ICON_SIZE * _PIXEL_RATIO)
    pixmap.setDevicePixelRatio(_PIXEL_RATIO)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(_pen(_colour_of(icon)))
    _PAINTERS[icon](painter)
    painter.end()
    return QIcon(pixmap)


def _colour_of(icon: ButtonIcon) -> str:
    if icon == ButtonIcon.DELETE_THREAD:
        return style.DELETE_ICON
    if icon in (ButtonIcon.VOICE_MUTED, ButtonIcon.MICROPHONE_MUTED):
        return style.BUTTON_ICON_MUTED
    return style.BUTTON_ICON


def _pen(colour: str) -> QPen:
    pen = QPen(QColor(colour))
    pen.setWidthF(_LINE_WIDTH)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _paint_whole_talk(painter: QPainter) -> None:
    painter.drawLine(QPointF(3, 5), QPointF(15, 5))
    painter.drawLine(QPointF(3, 9), QPointF(15, 9))
    painter.drawLine(QPointF(3, 13), QPointF(10, 13))


def _paint_voice(painter: QPainter) -> None:
    _paint_speaker(painter)
    painter.drawArc(QRectF(7, 6, 6, 6), -60 * 16, 120 * 16)
    painter.drawArc(QRectF(5, 3, 12, 12), -60 * 16, 120 * 16)


def _paint_voice_muted(painter: QPainter) -> None:
    _paint_speaker(painter)
    _paint_strike(painter)


def _paint_microphone(painter: QPainter) -> None:
    painter.drawRoundedRect(QRectF(6.5, 2, 5, 9), 2.5, 2.5)
    painter.drawArc(QRectF(4, 5, 10, 9), 180 * 16, 180 * 16)
    painter.drawLine(QPointF(9, 14), QPointF(9, 16))
    painter.drawLine(QPointF(6.5, 16), QPointF(11.5, 16))


def _paint_microphone_muted(painter: QPainter) -> None:
    _paint_microphone(painter)
    _paint_strike(painter)


def _paint_delete_thread(painter: QPainter) -> None:
    # The lid with a small handle on top.
    painter.drawLine(QPointF(3, 5), QPointF(15, 5))
    painter.drawLine(QPointF(7.5, 5), QPointF(7.5, 3))
    painter.drawLine(QPointF(7.5, 3), QPointF(10.5, 3))
    painter.drawLine(QPointF(10.5, 3), QPointF(10.5, 5))
    # The body, narrower at the bottom, with two upright lines in it.
    body = QPainterPath()
    body.moveTo(4.5, 7)
    body.lineTo(13.5, 7)
    body.lineTo(12.5, 15.5)
    body.lineTo(5.5, 15.5)
    body.closeSubpath()
    painter.drawPath(body)
    painter.drawLine(QPointF(7.5, 9), QPointF(7.5, 13.5))
    painter.drawLine(QPointF(10.5, 9), QPointF(10.5, 13.5))


def _paint_speaker(painter: QPainter) -> None:
    speaker = QPainterPath()
    speaker.moveTo(2.5, 7)
    speaker.lineTo(5.5, 7)
    speaker.lineTo(9, 4)
    speaker.lineTo(9, 14)
    speaker.lineTo(5.5, 11)
    speaker.lineTo(2.5, 11)
    speaker.closeSubpath()
    painter.drawPath(speaker)


def _paint_strike(painter: QPainter) -> None:
    painter.drawLine(QPointF(2.5, 2.5), QPointF(15.5, 15.5))


_PAINTERS = {
    ButtonIcon.WHOLE_TALK: _paint_whole_talk,
    ButtonIcon.VOICE: _paint_voice,
    ButtonIcon.VOICE_MUTED: _paint_voice_muted,
    ButtonIcon.MICROPHONE: _paint_microphone,
    ButtonIcon.MICROPHONE_MUTED: _paint_microphone_muted,
    ButtonIcon.DELETE_THREAD: _paint_delete_thread,
}

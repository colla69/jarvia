"""The input line of the window, which also takes a pasted picture."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QGuiApplication, QImage, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QLineEdit


class PictureInput(QLineEdit):
    """A `QLineEdit` that sends `picture_pasted` when the owner pastes a picture.

    A paste of a text, or of a picture together with a text, works as in any input line.

    Example:
        line = PictureInput()
        line.picture_pasted.connect(keep_picture)
    """

    picture_pasted = Signal(QImage)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.matches(QKeySequence.StandardKey.Paste):
            picture = _clipboard_picture_without_text()
            if picture is not None:
                self.picture_pasted.emit(picture)
                return
        super().keyPressEvent(event)


def _clipboard_picture_without_text() -> QImage | None:
    contents = QGuiApplication.clipboard().mimeData()
    if contents is None or contents.hasText() or not contents.hasImage():
        return None
    picture = QGuiApplication.clipboard().image()
    return None if picture.isNull() else picture

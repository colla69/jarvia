"""The input field of the window, which takes several lines and a pasted picture."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QImage, QKeyEvent, QKeySequence, QResizeEvent
from PySide6.QtWidgets import QPlainTextEdit, QSizePolicy, QWidget

MOST_VISIBLE_LINES = 5
ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class PictureInput(QPlainTextEdit):
    """A `QPlainTextEdit` of one to five lines that sends `returnPressed` on Enter.

    Shift+Enter starts a new line. Enter sends `returnPressed` and inserts nothing. The field
    grows with the text up to `MOST_VISIBLE_LINES` and then scrolls. A paste of a picture
    without a text sends `picture_pasted`. A pasted text keeps its line breaks.

    Example:
        field = PictureInput()
        field.returnPressed.connect(send_typed_text)
        field.picture_pasted.connect(keep_picture)
    """

    picture_pasted = Signal(QImage)
    returnPressed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().documentLayout().documentSizeChanged.connect(self._fit_height_to_text)
        self._fit_height_to_text()

    def text(self) -> str:
        return self.toPlainText()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in ENTER_KEYS:
            shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._press_enter(shift_held=shift_held)
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            picture = _clipboard_picture_without_text()
            if picture is not None:
                self.picture_pasted.emit(picture)
                return
        super().keyPressEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_height_to_text()

    def _press_enter(self, *, shift_held: bool) -> None:
        if shift_held:
            self.insertPlainText("\n")
            self.ensureCursorVisible()
        else:
            self.returnPressed.emit()

    def _fit_height_to_text(self) -> None:
        # The plain text layout counts its size in lines, wrapped lines included.
        lines = int(self.document().documentLayout().documentSize().height())
        visible_lines = max(1, min(MOST_VISIBLE_LINES, lines))
        text_height = visible_lines * self.fontMetrics().lineSpacing()
        margins = self.contentsMargins()
        around_text = (
            2 * self.frameWidth()
            + margins.top()
            + margins.bottom()
            + round(2 * self.document().documentMargin())
        )
        height = text_height + around_text
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setFixedHeight(height)


def _clipboard_picture_without_text() -> QImage | None:
    contents = QGuiApplication.clipboard().mimeData()
    if contents is None or contents.hasText() or not contents.hasImage():
        return None
    picture = QGuiApplication.clipboard().image()
    return None if picture.isNull() else picture

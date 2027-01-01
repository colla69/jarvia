"""A chat: the owner's lines in bubbles on the right, the other lines in bubbles on the left."""

import html
from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QResizeEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from jarvia.desk import style
from jarvia.desk.link_text import text_with_links

MOST_CHAT_LINES = 200
# The widest a bubble gets, as a part of the width of the view.
BUBBLE_WIDTH_SHARE = 0.8
CODE_FENCE = "```"
# `pre` keeps the line breaks and spaces of the code.
_CODE_BLOCK_START = '<pre style="font-family: monospace; margin: 0px;">'


class ChatSide(Enum):
    OWNER = "owner"
    OTHER = "other"
    NOTE = "note"


@dataclass(frozen=True)
class ChatLine:
    """One line of a chat. `name` and `time_text` may be empty."""

    side: ChatSide
    name: str
    time_text: str
    text: str


BUBBLE_OBJECT_NAMES = {
    ChatSide.OWNER: "chatOwnerBubble",
    ChatSide.OTHER: "chatOtherBubble",
}


class ChatView(QScrollArea):
    """Shows chat lines as bubbles, the newest at the bottom.

    Above the first bubble of a speaker stand the name and the time. The same lines again
    change nothing, so the owner keeps the place they scrolled to. New lines scroll to the
    bottom.

    Example:
        view = ChatView()
        view.show_lines([
            ChatLine(ChatSide.OWNER, "You", "21:58", "How is the build?"),
            ChatLine(ChatSide.OTHER, "Jarvia", "21:58", "It is done."),
        ])
    """

    def __init__(self, most_lines: int = MOST_CHAT_LINES) -> None:
        super().__init__()
        self._most_lines = most_lines
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._shown_lines: list[ChatLine] = []
        self._bubbles: list[QLabel] = []
        self._follows_the_bottom = False
        self._content = QWidget()
        self._line_list = QVBoxLayout(self._content)
        self._line_list.addStretch(1)
        self.setWidget(self._content)
        scroll_bar = self.verticalScrollBar()
        # The height of the bubbles is known only after Qt lays them out.
        scroll_bar.rangeChanged.connect(self._go_to_the_bottom_if_following)
        scroll_bar.actionTriggered.connect(self._stop_following_the_bottom)

    @property
    def shown_lines(self) -> list[ChatLine]:
        return list(self._shown_lines)

    def show_lines(self, lines: list[ChatLine]) -> None:
        newest_lines = lines[-self._most_lines :]
        if newest_lines == self._shown_lines:
            return
        self._shown_lines = list(newest_lines)
        self._build_rows()
        self._follows_the_bottom = True
        self._go_to_the_bottom_if_following()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_bubble_widths()

    def _build_rows(self) -> None:
        _remove_rows(self._line_list)
        self._bubbles = []
        line_before: ChatLine | None = None
        for line in self._shown_lines:
            if line.side == ChatSide.NOTE:
                note = _chat_label("chatNote", line.text)
                note.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self._add_row(note, line.side)
            else:
                head_text = _head_text(line, line_before)
                if head_text:
                    self._add_row(_chat_label("chatLineHead", head_text), line.side)
                bubble = _chat_label(BUBBLE_OBJECT_NAMES[line.side], line.text)
                if line.side == ChatSide.OTHER:
                    let_links_open(bubble)
                    bubble.setText(text_with_code_blocks(line.text))
                self._bubbles.append(bubble)
                self._add_row(bubble, line.side)
            line_before = line
        self._fit_bubble_widths()

    def _add_row(self, label: QLabel, side: ChatSide) -> None:
        row = QHBoxLayout()
        if side == ChatSide.NOTE:
            row.addWidget(label, stretch=1)
        elif side == ChatSide.OWNER:
            row.addStretch(1)
            row.addWidget(label)
        else:
            row.addWidget(label)
            row.addStretch(1)
        # Before the stretch at the end, so the lines stand at the top of a short chat.
        self._line_list.insertLayout(self._line_list.count() - 1, row)

    def _fit_bubble_widths(self) -> None:
        widest = int(self.viewport().width() * BUBBLE_WIDTH_SHARE)
        for bubble in self._bubbles:
            bubble.setMaximumWidth(widest)

    def _go_to_the_bottom_if_following(self) -> None:
        if self._follows_the_bottom:
            scroll_bar = self.verticalScrollBar()
            scroll_bar.setValue(scroll_bar.maximum())

    def _stop_following_the_bottom(self) -> None:
        self._follows_the_bottom = False


def _head_text(line: ChatLine, line_before: ChatLine | None) -> str:
    """`NAME  TIME` above the first line of a speaker, or an empty text."""
    speaker_changes = (
        line_before is None or line_before.side != line.side or line_before.name != line.name
    )
    if not speaker_changes:
        return ""
    return "  ".join(part for part in (line.name, line.time_text) if part)


def _chat_label(object_name: str, text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    # A line could look like HTML, and must show as it is.
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return label


def let_links_open(label: QLabel) -> None:
    """Make the label show rich text whose links open the browser on a click.

    Give the label its text through `linked_text`.

    Example:
        let_links_open(label)
        label.setText(linked_text("See [issue 42](https://example.org/42)."))
    """
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    # The flags above give the label focus on a click. The input line must keep it.
    label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    label.linkActivated.connect(_open_in_browser)
    # Qt hands over an empty address when the mouse leaves the link, which clears the tip.
    label.linkHovered.connect(label.setToolTip)


def linked_text(text: str) -> str:
    """The text as rich text, with each web address as a link in the colour of links."""
    return text_with_links(text, style.LINK)


def text_with_code_blocks(text: str) -> str:
    """The text as rich text: code between fence lines in a fixed-width font, the rest linked.

    A fence line starts with three backticks and is not shown. Code keeps its line breaks and
    spaces, and shows no links.

    Example:
        bubble.setText(text_with_code_blocks("Run it so:\\n```\\nscripts/test.sh\\n```"))
    """
    parts = []
    for is_code, part_lines in _code_and_text_parts(text):
        part = "\n".join(part_lines)
        if is_code:
            parts.append(_CODE_BLOCK_START + html.escape(part, quote=False) + "</pre>")
        elif part:
            parts.append(linked_text(part))
    return "".join(parts)


def _code_and_text_parts(text: str) -> list[tuple[bool, list[str]]]:
    """The text cut at its fence lines, each part with whether it is code."""
    parts: list[tuple[bool, list[str]]] = [(False, [])]
    for text_line in text.split("\n"):
        if text_line.startswith(CODE_FENCE):
            is_code = not parts[-1][0]
            parts.append((is_code, []))
        else:
            parts[-1][1].append(text_line)
    return parts


def _open_in_browser(address: str) -> None:
    QDesktopServices.openUrl(QUrl(address))


def _remove_rows(line_list: QVBoxLayout) -> None:
    # Every item but the stretch at the end is a row of one label, maybe with a stretch.
    while line_list.count() > 1:
        row = line_list.takeAt(0).layout()
        while row.count():
            widget = row.takeAt(0).widget()
            if widget is not None:
                # Out of the view at once, not only when Qt deletes it later.
                widget.setParent(None)
                widget.deleteLater()
        row.deleteLater()

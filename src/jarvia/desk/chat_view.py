"""A chat: the owner's lines on the right, the other lines on the left, in one text document."""

from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import QFrame, QLabel, QTextBrowser

from jarvia.desk import style
from jarvia.desk.link_text import text_pieces, text_with_links

MOST_CHAT_LINES = 200
# Qt lays out a document in the main thread. A build of more lines than this draws the newest
# first, and the older ones above in pieces of this size, so the window reacts in between.
LINES_PER_PIECE = 50
# How far a line of one speaker stays from the side of the other, in pixels.
BUBBLE_INDENT = 48
BUBBLE_GAP = 6
SMALL_TEXT_PIXELS = 11
CODE_FENCE = "```"
CODE_FONT = "monospace"
# Keeps a line break inside one block, so that one chat line stays one bubble.
LINE_SEPARATOR = " "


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


BUBBLE_COLOURS = {
    ChatSide.OWNER: style.CHAT_OWNER_BUBBLE,
    ChatSide.OTHER: style.CHAT_OTHER_BUBBLE,
}
SIDE_ALIGNMENTS = {
    ChatSide.OWNER: Qt.AlignmentFlag.AlignRight,
    ChatSide.OTHER: Qt.AlignmentFlag.AlignLeft,
    ChatSide.NOTE: Qt.AlignmentFlag.AlignHCenter,
}


class ChatView(QTextBrowser):
    """Shows chat lines as blocks of one document, the newest at the bottom.

    Above the first line of a speaker stand the name and the time. The same lines again
    change nothing, so the owner keeps the place they scrolled to. New lines scroll to the
    bottom. The view draws only what changed: added lines at the end, a new last line, or
    lines that fell off the start.

    Example:
        view = ChatView()
        view.show_lines([
            ChatLine(ChatSide.OWNER, "You", "21:58", "How is the build?"),
            ChatLine(ChatSide.OTHER, "Jarvia", "21:58", "It is done."),
        ])
    """

    def __init__(self, most_lines: int = MOST_CHAT_LINES) -> None:
        super().__init__()
        self.setObjectName("chatView")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._most_lines = most_lines
        self.setOpenLinks(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        # The input line of the window keeps the focus.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.anchorClicked.connect(_open_url_in_browser)
        # Qt hands over an empty address when the mouse leaves the link, which clears the tip.
        self.highlighted.connect(lambda address: self.setToolTip(address.toString()))
        self.document().setUndoRedoEnabled(False)
        self._shown_lines: list[ChatLine] = []
        # The document holds the newest of the shown lines: block 0 stays empty, then the
        # blocks of each drawn line in order. This list holds how many blocks each one takes.
        self._drawn_block_counts: list[int] = []
        self._follows_the_bottom = False
        # Set while older lines arrive above a place the owner scrolled to.
        self._distance_from_the_bottom: int | None = None
        self._older_lines_timer = QTimer(self)
        self._older_lines_timer.setInterval(0)
        self._older_lines_timer.setSingleShot(True)
        self._older_lines_timer.timeout.connect(self._draw_a_piece_of_older_lines)
        scroll_bar = self.verticalScrollBar()
        # The height of the lines is known only after Qt lays them out.
        scroll_bar.rangeChanged.connect(self._keep_the_scroll_place)
        scroll_bar.actionTriggered.connect(self._stop_following_the_bottom)

    @property
    def shown_lines(self) -> list[ChatLine]:
        return list(self._shown_lines)

    @property
    def draws_older_lines(self) -> bool:
        """True while older lines still wait to be drawn above the newest ones."""
        return self._undrawn_line_count() > 0

    def show_lines(self, lines: list[ChatLine]) -> None:
        newest_lines = list(lines[-self._most_lines :])
        if newest_lines == self._shown_lines:
            return
        lines_before = self._shown_lines
        self._shown_lines = newest_lines
        change = _change_between(lines_before, newest_lines)
        if change is None or len(newest_lines) - change.kept_count > LINES_PER_PIECE:
            self._draw_all_lines()
        else:
            self._draw_the_change(lines_before, change)
        self._follows_the_bottom = True
        self._distance_from_the_bottom = None
        self._keep_the_scroll_place()

    def _draw_all_lines(self) -> None:
        self._older_lines_timer.stop()
        self.document().clear()
        self._drawn_block_counts = []
        self._draw_a_piece_of_older_lines()

    def _draw_the_change(self, lines_before: list[ChatLine], change: "_Change") -> None:
        undrawn_before = len(lines_before) - len(self._drawn_block_counts)
        dropped_drawn_count = max(0, change.dropped_count - undrawn_before)
        if dropped_drawn_count:
            self._remove_drawn_lines(0, dropped_drawn_count)
        replaced_count = len(lines_before) - change.dropped_count - change.kept_count
        drawn_count = len(self._drawn_block_counts)
        if replaced_count:
            self._remove_drawn_lines(drawn_count - replaced_count, drawn_count)
        no_undrawn_line_is_left = change.dropped_count >= undrawn_before
        if change.dropped_count and no_undrawn_line_is_left:
            # The first line lost the line before it, so it may need its head now.
            self._remove_drawn_lines(0, 1)
            self._insert_lines(0, [self._shown_lines[0]], line_before=None)
        added_lines = self._shown_lines[change.kept_count :]
        line_before = self._shown_lines[change.kept_count - 1] if change.kept_count else None
        self._insert_lines(len(self._drawn_block_counts), added_lines, line_before)

    def _draw_a_piece_of_older_lines(self) -> None:
        undrawn_count = self._undrawn_line_count()
        if undrawn_count <= 0:
            return
        first = max(0, undrawn_count - LINES_PER_PIECE)
        line_before = self._shown_lines[first - 1] if first else None
        if not self._follows_the_bottom and self._drawn_block_counts:
            scroll_bar = self.verticalScrollBar()
            self._distance_from_the_bottom = scroll_bar.maximum() - scroll_bar.value()
        self._insert_lines(0, self._shown_lines[first:undrawn_count], line_before)
        if first:
            self._older_lines_timer.start()

    def _undrawn_line_count(self) -> int:
        return len(self._shown_lines) - len(self._drawn_block_counts)

    def _insert_lines(
        self, index: int, lines: list[ChatLine], line_before: ChatLine | None
    ) -> None:
        """Draw these lines before the drawn line at `index`."""
        document = self.document()
        block_before = document.findBlockByNumber(sum(self._drawn_block_counts[:index]))
        cursor = QTextCursor(document)
        cursor.setPosition(block_before.position() + block_before.length() - 1)
        cursor.beginEditBlock()
        block_counts = []
        for line in lines:
            count_before = document.blockCount()
            _write_line(cursor, line, line_before)
            block_counts.append(document.blockCount() - count_before)
            line_before = line
        cursor.endEditBlock()
        self._drawn_block_counts[index:index] = block_counts

    def _remove_drawn_lines(self, start: int, end: int) -> None:
        first_block_number = 1 + sum(self._drawn_block_counts[:start])
        block_count = sum(self._drawn_block_counts[start:end])
        del self._drawn_block_counts[start:end]
        if not block_count:
            return
        document = self.document()
        # From the end of the block before, so that the line break before the lines goes too.
        block_before = document.findBlockByNumber(first_block_number - 1)
        last_block = document.findBlockByNumber(first_block_number + block_count - 1)
        cursor = QTextCursor(document)
        cursor.setPosition(block_before.position() + block_before.length() - 1)
        cursor.setPosition(
            last_block.position() + last_block.length() - 1, QTextCursor.MoveMode.KeepAnchor
        )
        cursor.removeSelectedText()

    def _keep_the_scroll_place(self) -> None:
        scroll_bar = self.verticalScrollBar()
        if self._follows_the_bottom:
            scroll_bar.setValue(scroll_bar.maximum())
        elif self._distance_from_the_bottom is not None:
            scroll_bar.setValue(scroll_bar.maximum() - self._distance_from_the_bottom)

    def _stop_following_the_bottom(self) -> None:
        self._follows_the_bottom = False
        self._distance_from_the_bottom = None


@dataclass(frozen=True)
class _Change:
    """The lines shown before, less `dropped_count` at the start, keep their first `kept_count`
    lines at the start of the new lines. The lines after those are drawn anew."""

    dropped_count: int
    kept_count: int


def _change_between(lines_before: list[ChatLine], new_lines: list[ChatLine]) -> _Change | None:
    """How the new lines follow from the lines before, or None when all must be drawn anew."""
    if not lines_before or not new_lines:
        return None
    for dropped_count, line in enumerate(lines_before):
        if line != new_lines[0]:
            continue
        rest = lines_before[dropped_count:]
        if new_lines[: len(rest)] == rest:
            return _Change(dropped_count, len(rest))
        # Only the last line changed, such as a line that is still being written.
        if len(new_lines) >= len(rest) and new_lines[: len(rest) - 1] == rest[:-1]:
            return _Change(dropped_count, len(rest) - 1)
    return None


def _write_line(cursor: QTextCursor, line: ChatLine, line_before: ChatLine | None) -> None:
    if line.side == ChatSide.NOTE:
        _write_block(cursor, _small_block_format(line.side), _small_char_format(), line.text)
        return
    head_text = _head_text(line, line_before)
    if head_text:
        _write_block(cursor, _small_block_format(line.side), _small_char_format(), head_text)
    if line.side == ChatSide.OWNER:
        # The owner's words show as they are, without links.
        _write_block(cursor, _bubble_block_format(line.side), QTextCharFormat(), line.text)
        return
    for is_code, part_lines in _code_and_text_parts(line.text):
        part = "\n".join(part_lines)
        if is_code:
            _write_block(cursor, _bubble_block_format(line.side), _code_char_format(), part)
        elif part:
            cursor.insertBlock(_bubble_block_format(line.side), QTextCharFormat())
            _write_linked_text(cursor, part)


def _write_block(
    cursor: QTextCursor, block_format: QTextBlockFormat, char_format: QTextCharFormat, text: str
) -> None:
    cursor.insertBlock(block_format, char_format)
    cursor.insertText(text.replace("\n", LINE_SEPARATOR), char_format)


def _write_linked_text(cursor: QTextCursor, text: str) -> None:
    for piece in text_pieces(text):
        words = piece.words.replace("\n", LINE_SEPARATOR)
        if piece.address is None:
            cursor.insertText(words, QTextCharFormat())
        else:
            cursor.insertText(words, _link_char_format(piece.address))


def _bubble_block_format(side: ChatSide) -> QTextBlockFormat:
    block_format = QTextBlockFormat()
    block_format.setAlignment(SIDE_ALIGNMENTS[side])
    block_format.setBackground(QColor(BUBBLE_COLOURS[side]))
    if side == ChatSide.OWNER:
        block_format.setLeftMargin(BUBBLE_INDENT)
    else:
        block_format.setRightMargin(BUBBLE_INDENT)
    return block_format


def _small_block_format(side: ChatSide) -> QTextBlockFormat:
    block_format = QTextBlockFormat()
    block_format.setAlignment(SIDE_ALIGNMENTS[side])
    block_format.setTopMargin(BUBBLE_GAP)
    return block_format


def _small_char_format() -> QTextCharFormat:
    char_format = QTextCharFormat()
    char_format.setForeground(QColor(style.LAST_ANSWER))
    char_format.setProperty(QTextFormat.Property.FontPixelSize, SMALL_TEXT_PIXELS)
    return char_format


def _code_char_format() -> QTextCharFormat:
    char_format = QTextCharFormat()
    char_format.setFontFamilies([CODE_FONT])
    return char_format


def _link_char_format(address: str) -> QTextCharFormat:
    char_format = QTextCharFormat()
    char_format.setAnchor(True)
    char_format.setAnchorHref(address)
    char_format.setForeground(QColor(style.LINK))
    char_format.setFontUnderline(True)
    return char_format


def _head_text(line: ChatLine, line_before: ChatLine | None) -> str:
    """`NAME  TIME` above the first line of a speaker, or an empty text."""
    speaker_changes = (
        line_before is None or line_before.side != line.side or line_before.name != line.name
    )
    if not speaker_changes:
        return ""
    return "  ".join(part for part in (line.name, line.time_text) if part)


def _code_and_text_parts(text: str) -> list[tuple[bool, list[str]]]:
    """The text cut at its fence lines, each part with whether it is code.

    A fence line starts with three backticks and is not shown.
    """
    parts: list[tuple[bool, list[str]]] = [(False, [])]
    for text_line in text.split("\n"):
        if text_line.startswith(CODE_FENCE):
            is_code = not parts[-1][0]
            parts.append((is_code, []))
        else:
            parts[-1][1].append(text_line)
    return parts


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


def _open_url_in_browser(address: QUrl) -> None:
    QDesktopServices.openUrl(address)


def _open_in_browser(address: str) -> None:
    QDesktopServices.openUrl(QUrl(address))

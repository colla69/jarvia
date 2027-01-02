import time

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from jarvia.desk import chat_view, style  # noqa: E402
from jarvia.desk.chat_view import (  # noqa: E402
    MOST_CHAT_LINES,
    ChatLine,
    ChatSide,
    ChatView,
)

WAIT_SECONDS = 2
LINE_SEPARATOR = " "


@pytest.fixture(scope="module")
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def view(application):
    created = ChatView()
    created.resize(400, 300)
    yield created
    created.deleteLater()


def owner_line(text: str, name: str = "You", time_text: str = "21:58") -> ChatLine:
    return ChatLine(ChatSide.OWNER, name, time_text, text)


def other_line(text: str, name: str = "Jarvia", time_text: str = "21:59") -> ChatLine:
    return ChatLine(ChatSide.OTHER, name, time_text, text)


def many_lines(count: int) -> list[ChatLine]:
    return [other_line(f"Line {number}", name=f"speaker {number}") for number in range(count)]


def long_lines(count: int) -> list[ChatLine]:
    # About 5000 characters each, as a long answer of a session.
    return [other_line(f"Line {number} " + "word " * 1000) for number in range(count)]


def wait_until(condition) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, "the view did not change in time"
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def shown_and_laid_out(view: ChatView) -> ChatView:
    view.show()
    QtWidgets.QApplication.processEvents()
    return view


def blocks(view: ChatView) -> list:
    """The blocks of the document, without the empty one at its start."""
    found = []
    block = view.document().begin()
    while block.isValid():
        found.append(block)
        block = block.next()
    return found[1:]


def block_texts(view: ChatView) -> list[str]:
    return [block.text() for block in blocks(view)]


def block_with_text(view: ChatView, text: str):
    return next(block for block in blocks(view) if block.text() == text)


def alignment(block) -> Qt.AlignmentFlag:
    return block.blockFormat().alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask


def background(block) -> QColor:
    return block.blockFormat().background().color()


def test_an_owner_line_stands_right_and_another_line_left(view):
    view.show_lines([owner_line("How is the build?"), other_line("It is done.")])
    shown_and_laid_out(view)

    owner_block = block_with_text(view, "How is the build?")
    other_block = block_with_text(view, "It is done.")
    assert alignment(owner_block) == Qt.AlignmentFlag.AlignRight
    assert alignment(other_block) == Qt.AlignmentFlag.AlignLeft
    assert background(owner_block) == QColor(style.CHAT_OWNER_BUBBLE)
    assert other_block.blockFormat().background().style() == Qt.BrushStyle.NoBrush
    assert owner_block.blockFormat().leftMargin() > 0
    assert other_block.blockFormat().rightMargin() > 0


def test_the_head_shows_name_and_time_only_when_the_speaker_changes(view):
    view.show_lines(
        [
            owner_line("How is the build?"),
            other_line("It is done."),
            other_line("Tests pass."),
            other_line("alpha is done.", name="", time_text="22:01"),
            other_line("No name, no time.", name="", time_text=""),
        ]
    )

    assert block_texts(view) == [
        "You  21:58",
        "How is the build?",
        "Jarvia  21:59",
        "It is done.",
        "Tests pass.",
        "22:01",
        "alpha is done.",
        "No name, no time.",
    ]
    assert alignment(block_with_text(view, "You  21:58")) == Qt.AlignmentFlag.AlignRight


def test_a_note_line_stands_in_the_middle_without_a_bubble(view):
    view.show_lines([ChatLine(ChatSide.NOTE, "", "", "Jarvia is thinking …")])

    assert block_texts(view) == ["Jarvia is thinking …"]
    note_block = block_with_text(view, "Jarvia is thinking …")
    assert alignment(note_block) == Qt.AlignmentFlag.AlignHCenter
    assert note_block.blockFormat().background().style() == Qt.BrushStyle.NoBrush


def test_text_that_looks_like_html_shows_as_it_is(view):
    view.show_lines([owner_line("<b>mine</b>"), other_line("<b>bold</b>")])

    assert "<b>mine</b>" in block_texts(view)
    assert "<b>bold</b>" in block_texts(view)


def test_a_line_break_stays_inside_one_bubble(view):
    view.show_lines([owner_line("first\nsecond"), other_line("one\ntwo")])

    assert f"first{LINE_SEPARATOR}second" in block_texts(view)
    assert f"one{LINE_SEPARATOR}two" in block_texts(view)


def test_the_view_takes_no_focus(view):
    view.show_lines([other_line("See https://example.org/42")])

    assert view.focusPolicy() == Qt.FocusPolicy.NoFocus


def test_the_same_lines_again_keep_the_scroll_place(view):
    lines = many_lines(40)
    view.show_lines(lines)
    shown_and_laid_out(view)
    scroll_bar = view.verticalScrollBar()
    scroll_bar.triggerAction(QtWidgets.QAbstractSlider.SliderAction.SliderToMinimum)

    view.show_lines(list(lines))
    QtWidgets.QApplication.processEvents()

    assert scroll_bar.maximum() > 0
    assert scroll_bar.value() == 0


def test_new_lines_scroll_to_the_bottom(view):
    view.show_lines(many_lines(40))
    shown_and_laid_out(view)
    scroll_bar = view.verticalScrollBar()
    scroll_bar.triggerAction(QtWidgets.QAbstractSlider.SliderAction.SliderToMinimum)

    view.show_lines(many_lines(41))

    # The new lines are laid out only over a few turns of the event loop.
    wait_until(lambda: scroll_bar.maximum() > 0 and scroll_bar.value() == scroll_bar.maximum())


def test_only_the_last_200_lines_show(view):
    lines = many_lines(MOST_CHAT_LINES + 5)

    view.show_lines(lines)
    wait_until(lambda: not view.draws_older_lines)

    assert MOST_CHAT_LINES == 200
    assert view.shown_lines == lines[-200:]
    assert block_texts(view)[:2] == ["speaker 5  21:59", "Line 5"]
    assert len(block_texts(view)) == 400


def test_an_added_line_is_drawn_after_the_others(view):
    view.show_lines([other_line("one"), other_line("two")])

    view.show_lines([other_line("one"), other_line("two"), owner_line("three")])

    assert block_texts(view) == ["Jarvia  21:59", "one", "two", "You  21:58", "three"]


def test_a_changed_last_line_replaces_only_that_line(view):
    view.show_lines([other_line("one"), owner_line("Is the …", name="")])

    view.show_lines([other_line("one"), owner_line("Is the build done?", name="")])

    assert block_texts(view) == ["Jarvia  21:59", "one", "21:58", "Is the build done?"]


def speaking_line(text: str) -> ChatLine:
    return ChatLine(ChatSide.OWNER_SPEAKING, "", "", text)


def test_a_line_the_owner_is_speaking_is_italic_on_the_owner_side(view):
    view.show_lines([other_line("one"), speaking_line("Is the …")])

    speaking_block = block_with_text(view, "Is the …")
    assert italic_fragments(speaking_block) == [True]
    assert alignment(speaking_block) == Qt.AlignmentFlag.AlignRight
    assert background(speaking_block) == QColor(style.CHAT_OWNER_SPEAKING_BUBBLE)
    assert background(speaking_block).alpha() < QColor(style.CHAT_OWNER_BUBBLE).alpha()


def test_an_owner_line_has_only_a_hint_of_blue(view):
    view.show_lines([owner_line("How is the build?")])

    owner_colour = background(block_with_text(view, "How is the build?"))
    assert 30 <= owner_colour.alpha() <= 50
    assert owner_colour.blue() > owner_colour.red()


def italic_fragments(block) -> list[bool]:
    found = []
    iterator = block.begin()
    while not iterator.atEnd():
        found.append(iterator.fragment().charFormat().fontItalic())
        iterator += 1
    return found


def test_a_changed_speaking_line_does_not_redraw_the_lines_before_it(view):
    view.show_lines([other_line("one"), other_line("two"), speaking_line("Is the …")])
    # The removal of the last line starts at the end of the block "two", and Qt then resets the
    # state of that block; so only the blocks before it carry the mark.
    for block in blocks(view)[:2]:
        block.setUserState(7)

    view.show_lines([other_line("one"), other_line("two"), speaking_line("Is the build …")])

    assert block_texts(view) == ["Jarvia  21:59", "one", "two", "Is the build …"]
    assert [block.userState() for block in blocks(view)[:2]] == [7, 7]


def test_a_line_that_falls_off_the_start_gives_the_next_line_its_head(application):
    small_view = ChatView(most_lines=3)
    small_view.show_lines([owner_line("a"), owner_line("b"), other_line("c")])

    small_view.show_lines([owner_line("a"), owner_line("b"), other_line("c"), other_line("d")])

    assert small_view.shown_lines[0] == owner_line("b")
    assert block_texts(small_view) == ["You  21:58", "b", "Jarvia  21:59", "c", "d"]
    small_view.deleteLater()


def test_lines_that_fall_off_before_they_are_drawn_leave_the_head_on_top(application):
    small_view = ChatView(most_lines=60)
    lines = [other_line(f"Line {number}") for number in range(70)]
    small_view.show_lines(lines[:60])
    assert small_view.draws_older_lines

    # At once, so that the 10 older lines are still waiting when they fall off.
    small_view.show_lines(lines)

    assert not small_view.draws_older_lines
    assert block_texts(small_view)[:2] == ["Jarvia  21:59", "Line 10"]
    small_view.deleteLater()


def test_other_lines_at_the_start_draw_all_anew(view):
    view.show_lines([other_line("one"), other_line("two")])

    view.show_lines([owner_line("new"), other_line("two")])

    assert block_texts(view) == ["You  21:58", "new", "Jarvia  21:59", "two"]


def test_many_lines_draw_the_newest_first_and_the_older_ones_later(application):
    big_view = ChatView(most_lines=500)
    lines = many_lines(120)

    big_view.show_lines(lines)

    assert big_view.draws_older_lines
    assert block_texts(big_view)[-1] == "Line 119"
    assert "Line 0" not in block_texts(big_view)
    wait_until(lambda: not big_view.draws_older_lines)
    assert block_texts(big_view)[:2] == ["speaker 0  21:59", "Line 0"]
    assert len(block_texts(big_view)) == 240
    big_view.deleteLater()


def test_older_lines_keep_the_place_the_owner_scrolled_to(application):
    big_view = ChatView(most_lines=500)
    big_view.resize(400, 300)
    big_view.show()
    big_view.show_lines(many_lines(300))
    QtWidgets.QApplication.processEvents()
    scroll_bar = big_view.verticalScrollBar()
    scroll_bar.triggerAction(QtWidgets.QAbstractSlider.SliderAction.SliderSingleStepSub)
    distance_from_the_bottom = scroll_bar.maximum() - scroll_bar.value()

    wait_until(lambda: not big_view.draws_older_lines)
    QtWidgets.QApplication.processEvents()

    assert scroll_bar.maximum() - scroll_bar.value() == distance_from_the_bottom
    big_view.deleteLater()


def test_a_line_of_jarvia_shows_a_link(view):
    line = other_line("See [issue 42](https://example.org/42).")
    view.show_lines([line])

    assert "See issue 42." in block_texts(view)
    assert 'href="https://example.org/42"' in view.document().toHtml()
    assert view.textInteractionFlags() & Qt.TextInteractionFlag.LinksAccessibleByMouse
    assert view.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert view.shown_lines == [line]


def test_a_line_of_the_owner_shows_no_link(view):
    view.show_lines([owner_line("See [issue 42](https://example.org/42).")])

    assert block_texts(view)[-1] == "See [issue 42](https://example.org/42)."
    assert "href" not in view.document().toHtml()


def test_a_click_on_a_link_opens_the_browser(view, monkeypatch):
    opened = []

    class FakeDesktopServices:
        @staticmethod
        def openUrl(address):
            opened.append(address.toString())

    monkeypatch.setattr(chat_view, "QDesktopServices", FakeDesktopServices)
    view.show_lines([other_line("See [issue 42](https://example.org/42).")])

    view.highlighted.emit(QUrl("https://example.org/42"))
    view.anchorClicked.emit(QUrl("https://example.org/42"))

    assert opened == ["https://example.org/42"]
    assert view.toolTip() == "https://example.org/42"


def test_a_code_block_is_shown_in_a_fixed_width_font_without_its_fences(view):
    text = "Run it so:\n```bash\nscripts/test.sh  --all\n    second line\n```\nThen look."
    view.show_lines([other_line(text)])

    code = f"scripts/test.sh  --all{LINE_SEPARATOR}    second line"
    assert block_texts(view) == ["Jarvia  21:59", "Run it so:", code, "Then look."]
    code_block = block_with_text(view, code)
    assert "monospace" in code_block.charFormat().fontFamilies()
    assert "```" not in view.toPlainText()
    assert "bash" not in view.toPlainText()


def test_text_in_a_code_block_shows_no_link(view):
    view.show_lines([other_line("```\n<b>bold</b> & https://example.org\n```")])

    assert "<b>bold</b> & https://example.org" in block_texts(view)
    assert "href" not in view.document().toHtml()


def test_most_lines_sets_how_many_lines_the_view_keeps(application):
    small_view = ChatView(most_lines=3)
    lines = many_lines(5)

    small_view.show_lines(lines)

    assert small_view.shown_lines == lines[-3:]
    small_view.deleteLater()


# The limits below are wide on purpose, because CI is slow. Before the document, 40 such lines
# took 12 seconds, and 200 did not end within 100.


@pytest.fixture
def big_view(application):
    created = ChatView(most_lines=500)
    created.resize(700, 800)
    created.show()
    QtWidgets.QApplication.processEvents()
    yield created
    created.deleteLater()


def longest_call_while_drawing(view: ChatView, lines: list[ChatLine]) -> tuple[float, float]:
    """The seconds that showing the lines takes in all, and the longest single call."""
    started = time.monotonic()
    longest = seconds_of(lambda: view.show_lines(lines))
    while view.draws_older_lines:
        assert time.monotonic() - started < 10, "the view did not end drawing"
        longest = max(longest, seconds_of(QtWidgets.QApplication.processEvents))
    longest = max(longest, seconds_of(QtWidgets.QApplication.processEvents))
    return time.monotonic() - started, longest


def seconds_of(call) -> float:
    started = time.monotonic()
    call()
    return time.monotonic() - started


def test_500_long_lines_show_without_freezing_the_window(big_view):
    in_all, longest = longest_call_while_drawing(big_view, long_lines(500))

    assert in_all < 2
    assert longest < 0.5


def test_one_line_added_to_500_long_lines_is_quick(big_view):
    lines = long_lines(500)
    longest_call_while_drawing(big_view, lines)

    in_all, _longest = longest_call_while_drawing(big_view, [*lines, other_line("One more.")])

    assert in_all < 0.2
    assert big_view.shown_lines[-1] == other_line("One more.")


def test_a_resize_with_500_long_lines_is_quick(big_view):
    longest_call_while_drawing(big_view, long_lines(500))

    def resize_and_lay_out() -> None:
        big_view.resize(500, 800)
        QtWidgets.QApplication.processEvents()

    assert seconds_of(resize_and_lay_out) < 0.5

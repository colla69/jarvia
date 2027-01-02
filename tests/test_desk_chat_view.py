import time

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import Qt  # noqa: E402

from jarvia.desk import chat_view  # noqa: E402
from jarvia.desk.chat_view import MOST_CHAT_LINES, ChatLine, ChatSide, ChatView  # noqa: E402

WAIT_SECONDS = 2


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


def bubble(view: ChatView, object_name: str) -> QtWidgets.QLabel:
    return view.findChild(QtWidgets.QLabel, object_name)


def label_texts(view: ChatView, object_name: str) -> list[str]:
    return [label.text() for label in view.findChildren(QtWidgets.QLabel, object_name)]


def test_an_owner_line_stands_right_and_another_line_left(view):
    view.show_lines([owner_line("How is the build?"), other_line("It is done.")])
    shown_and_laid_out(view)

    owner_bubble = bubble(view, "chatOwnerBubble")
    other_bubble = bubble(view, "chatOtherBubble")
    assert owner_bubble.x() > other_bubble.x()
    assert owner_bubble.text() == "How is the build?"
    assert other_bubble.text() == "It is done."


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

    assert label_texts(view, "chatLineHead") == ["You  21:58", "Jarvia  21:59", "22:01"]


def test_a_note_line_has_no_bubble(view):
    view.show_lines([ChatLine(ChatSide.NOTE, "", "", "Jarvia is thinking …")])

    assert label_texts(view, "chatNote") == ["Jarvia is thinking …"]
    assert label_texts(view, "chatOwnerBubble") == []
    assert label_texts(view, "chatOtherBubble") == []
    assert label_texts(view, "chatLineHead") == []


def test_text_that_looks_like_html_shows_as_it_is(view):
    view.show_lines([owner_line("<b>mine</b>"), other_line("<b>bold</b>")])

    assert bubble(view, "chatOwnerBubble").text() == "<b>mine</b>"
    # Jarvia's bubble is rich text for its links, so the marks stand there escaped.
    assert bubble(view, "chatOtherBubble").text() == "&lt;b&gt;bold&lt;/b&gt;"


def test_a_bubble_with_links_takes_no_focus(view):
    view.show_lines([other_line("See https://example.org/42")])

    assert bubble(view, "chatOtherBubble").focusPolicy() == Qt.FocusPolicy.NoFocus


def test_the_same_lines_again_keep_the_scroll_place(view):
    lines = many_lines(60)
    view.show_lines(lines)
    shown_and_laid_out(view)
    scroll_bar = view.verticalScrollBar()
    scroll_bar.triggerAction(QtWidgets.QAbstractSlider.SliderAction.SliderToMinimum)

    view.show_lines(list(lines))
    QtWidgets.QApplication.processEvents()

    assert scroll_bar.maximum() > 0
    assert scroll_bar.value() == 0


def test_new_lines_scroll_to_the_bottom(view):
    view.show_lines(many_lines(60))
    shown_and_laid_out(view)
    scroll_bar = view.verticalScrollBar()
    scroll_bar.triggerAction(QtWidgets.QAbstractSlider.SliderAction.SliderToMinimum)

    view.show_lines(many_lines(61))

    # The new lines are laid out only over a few turns of the event loop.
    wait_until(lambda: scroll_bar.maximum() > 0 and scroll_bar.value() == scroll_bar.maximum())


def test_only_the_last_200_lines_show(view):
    lines = many_lines(MOST_CHAT_LINES + 5)

    view.show_lines(lines)

    assert MOST_CHAT_LINES == 200
    assert view.shown_lines == lines[-200:]
    assert len(label_texts(view, "chatOtherBubble")) == 200
    assert label_texts(view, "chatOtherBubble")[0] == "Line 5"


def test_a_bubble_is_at_most_80_percent_as_wide_as_the_view(view):
    view.show_lines([other_line("word " * 200)])
    shown_and_laid_out(view)

    view.resize(600, 300)
    QtWidgets.QApplication.processEvents()

    other_bubble = bubble(view, "chatOtherBubble")
    assert other_bubble.width() <= view.viewport().width() * 0.8
    assert other_bubble.width() > view.viewport().width() * 0.5


def test_a_line_of_jarvia_shows_a_link(view):
    line = other_line("See [issue 42](https://example.org/42).")
    view.show_lines([line])

    other_bubble = bubble(view, "chatOtherBubble")
    assert other_bubble.textFormat() == Qt.TextFormat.RichText
    assert '<a href="https://example.org/42"' in other_bubble.text()
    assert other_bubble.textInteractionFlags() & Qt.TextInteractionFlag.LinksAccessibleByMouse
    assert other_bubble.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert view.shown_lines == [line]


def test_a_line_of_the_owner_stays_plain_text(view):
    view.show_lines([owner_line("See [issue 42](https://example.org/42).")])

    owner_bubble = bubble(view, "chatOwnerBubble")
    assert owner_bubble.textFormat() == Qt.TextFormat.PlainText
    assert owner_bubble.text() == "See [issue 42](https://example.org/42)."


def test_a_click_on_a_link_opens_the_browser(view, monkeypatch):
    opened = []

    class FakeDesktopServices:
        @staticmethod
        def openUrl(address):
            opened.append(address.toString())

    monkeypatch.setattr(chat_view, "QDesktopServices", FakeDesktopServices)
    view.show_lines([other_line("See [issue 42](https://example.org/42).")])
    other_bubble = bubble(view, "chatOtherBubble")

    other_bubble.linkHovered.emit("https://example.org/42")
    other_bubble.linkActivated.emit("https://example.org/42")

    assert opened == ["https://example.org/42"]
    assert other_bubble.toolTip() == "https://example.org/42"


def test_a_code_block_is_shown_in_a_fixed_width_font_without_its_fences(view):
    text = "Run it so:\n```bash\nscripts/test.sh  --all\n    second line\n```\nThen look."
    view.show_lines([other_line(text)])

    shown = bubble(view, "chatOtherBubble").text()

    assert "```" not in shown
    assert "bash" not in shown
    assert "<pre" in shown and "monospace" in shown
    assert "scripts/test.sh  --all\n    second line</pre>" in shown
    assert shown.startswith("Run it so:")
    assert shown.endswith("Then look.")


def test_text_in_a_code_block_is_escaped(view):
    view.show_lines([other_line("```\n<b>bold</b> & https://example.org\n```")])

    shown = bubble(view, "chatOtherBubble").text()

    assert "&lt;b&gt;bold&lt;/b&gt; &amp; https://example.org</pre>" in shown
    assert "<a href" not in shown


def test_most_lines_sets_how_many_lines_the_view_keeps(application):
    small_view = ChatView(most_lines=3)
    lines = many_lines(5)

    small_view.show_lines(lines)

    assert small_view.shown_lines == lines[-3:]
    small_view.deleteLater()

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import Qt  # noqa: E402

from jarvia.desk.chat_view import MOST_CHAT_LINES, ChatLine, ChatSide, ChatView  # noqa: E402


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
    view.show_lines([other_line("<b>bold</b>")])

    other_bubble = bubble(view, "chatOtherBubble")
    assert other_bubble.textFormat() == Qt.TextFormat.PlainText
    assert other_bubble.text() == "<b>bold</b>"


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
    QtWidgets.QApplication.processEvents()

    assert scroll_bar.maximum() > 0
    assert scroll_bar.value() == scroll_bar.maximum()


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

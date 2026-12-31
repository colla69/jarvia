import pytest

from jarvia.books.book import UnreadableBook
from jarvia.books.formats.rich_text import RichTextFormat

LETTER = (
    r"{\rtf1\ansi{\info{\title A Made-Up Letter}{\author Ada Example}}"
    r"\pard Dear friend,\par It was a {\b long} day.\par Caf\'e9 time.\par}"
)
BOOK = r"{\rtf1\ansi \pard Before.\par Chapter 1\par It began.\par Chapter 2\par It ended.\par}"


def test_reads_title_and_author_from_the_info_group(tmp_path):
    path = tmp_path / "letter.rtf"
    path.write_text(LETTER)

    details = RichTextFormat().read_details(path)

    assert (details.title, details.author) == ("A Made-Up Letter", "Ada Example")


@pytest.mark.parametrize(
    ("codepage", "title", "expected"),
    [
        ("", r"Caf\'e9", "Café"),
        ("", r"Caf\u233?", "Café"),
        ("", r"Smile \u-10179?\u-8704?", "Smile \U0001f600"),
        (r"\ansicpg1251", r"\'cb\'e5\'f1", "Лес"),
        ("", "", "The File Name"),
    ],
)
def test_the_codes_in_a_title_are_decoded(tmp_path, codepage, title, expected):
    path = tmp_path / "The File Name.rtf"
    path.write_text(r"{\rtf1\ansi" + codepage + r"{\info{\title " + title + r"}}\pard Hi.\par}")

    assert RichTextFormat().read_details(path).title == expected


def test_the_codes_in_an_author_are_decoded(tmp_path):
    path = tmp_path / "letter.rtf"
    path.write_text(r"{\rtf1\ansi{\info{\author Zo\'eb Example}}\pard Hi.\par}")

    assert RichTextFormat().read_details(path).author == "Zoë Example"


def test_a_text_without_headings_is_one_chapter(tmp_path):
    path = tmp_path / "letter.rtf"
    path.write_text(LETTER)

    (chapter,) = RichTextFormat().read_chapters(path)

    assert chapter.title == ""
    assert chapter.sentences() == ["Dear friend,", "It was a long day.", "Café time."]


def test_a_line_that_looks_like_a_chapter_heading_starts_a_chapter(tmp_path):
    path = tmp_path / "Made-Up Book.rtf"
    path.write_text(BOOK)

    chapters = RichTextFormat().read_chapters(path)

    assert [chapter.title for chapter in chapters] == ["", "Chapter 1", "Chapter 2"]
    assert RichTextFormat().read_details(path).title == "Made-Up Book"


def test_a_file_that_is_no_rich_text_is_unreadable(tmp_path):
    path = tmp_path / "fake.rtf"
    path.write_text("just text")

    with pytest.raises(UnreadableBook):
        RichTextFormat().read_details(path)

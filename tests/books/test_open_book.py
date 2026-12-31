import pytest

from books.made_up_books import VOYAGE, made_up_book
from jarvia.books.book import UnreadableBook
from jarvia.books.bookmarks import Place
from jarvia.books.open_book import OpenBook


def test_a_place_and_its_position_belong_together():
    text = OpenBook(VOYAGE)

    assert text.place_of(6) == Place(chapter=1, sentence=1)
    assert text.position_of(Place(chapter=1, sentence=1)) == 6
    assert text.sentence(6) == "Seven."


def test_a_place_that_the_changed_file_no_longer_has_becomes_the_nearest_one():
    text = OpenBook(VOYAGE)

    assert text.position_of(Place(chapter=0, sentence=99)) == 5
    assert text.position_of(Place(chapter=9, sentence=2)) == 0


def test_a_chapter_number_means_the_number_in_the_heading_before_the_place_in_the_list():
    text = OpenBook(
        made_up_book(
            "Numbers",
            "",
            {"Prologue": ["A start."], "Chapter 1: Out": ["On we go."], "Chapter II": ["Home."]},
        )
    )

    assert [text.chapter_called(number) for number in (0, 1, 2, 3, 4)] == [None, 1, 2, 2, None]


@pytest.mark.parametrize("title", ["CHAPTER I", "I.", "1", "One", "The Harbour"])
def test_text_before_the_first_title_does_not_take_the_number_of_a_chapter(title):
    text = OpenBook(made_up_book("Front", "", {"": ["A made-up licence."], title: ["On we go."]}))

    assert text.heading_at(0) == "Untitled part"
    assert text.chapter_called(1) == 1


def test_the_chapters_of_a_book_without_titles_are_numbered():
    text = OpenBook(made_up_book("Plain", "", {"": ["On we go."]}))

    assert text.heading_at(0) == "Chapter 1"


def test_a_chapter_without_text_still_has_a_place_of_its_own():
    text = OpenBook(made_up_book("Parts", "", {"Part One": [], "The Start": ["Hello there."]}))

    assert text.sentence(text.start_of(0)) == "Part One"
    assert text.start_of(1) == 1


def test_a_book_without_chapters_is_unreadable():
    with pytest.raises(UnreadableBook):
        OpenBook(made_up_book("Nothing", "", {}))

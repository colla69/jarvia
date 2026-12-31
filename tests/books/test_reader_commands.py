import threading

import pytest

from books.made_up_books import VOYAGE, ReaderDesk, made_up_book
from jarvia.books.book import Book, UnreadableBook
from jarvia.books.bookmarks import Bookmarks, Place
from jarvia.books.commands import ReaderReflex
from jarvia.books.converted import NEEDS_CALIBRE, ConvertedFormat
from jarvia.books.formats.comic import ComicFormat

VOYAGE_HOME = made_up_book("The Voyage Home", "Ben Sample", {"Back": ["We sail."]})


@pytest.fixture
def desk(tmp_path):
    return ReaderDesk(tmp_path / "bookmarks.json")


# Starting


@pytest.mark.parametrize(
    "utterance",
    [
        "read the made-up voyage",
        "Read me The Made-Up Voyage.",
        "please read made up voyage",
        "read voyage, please",
        "READ THE BOOK VOYAGE BY ADA EXAMPLE!",
    ],
)
def test_read_starts_a_book_with_its_title_and_chapter(desk, utterance):
    assert desk.reply_to(utterance) == []

    assert desk.read(3) == ["The Made-Up Voyage.", "The Harbour.", "One."]


def test_read_goes_on_at_the_bookmark_of_the_book(desk):
    desk.start_voyage(sentences_read=4)
    desk.reply_to("stop")

    desk.reply_to("read voyage")

    assert desk.read(3) == ["The Made-Up Voyage.", "The Harbour.", "Five."]


def test_read_says_when_no_book_matches(desk):
    assert desk.reply_to("read the unknown sample") == ["No book matches that."]


def test_read_says_when_the_library_is_not_ready(desk):
    reflex = ReaderReflex(desk.reader, lambda: None, desk.speaker, threading.Lock())

    assert reflex.handle("read voyage")

    assert desk.speaker.spoken == ["Still looking through your books."]


def test_read_says_when_the_book_cannot_be_opened(tmp_path):
    class BrokenFormat:
        suffix = ".made-up"

        def read_chapters(self, path):
            raise UnreadableBook("made-up damage")

    book = Book(tmp_path / "x.made-up", "Damaged", "", BrokenFormat())
    desk = ReaderDesk(tmp_path / "bookmarks.json", [book])

    assert desk.reply_to("read damaged") == ["I can't open that book."]
    assert desk.read(1) == []


def test_read_says_why_a_comic_cannot_be_read(tmp_path):
    comic = Book(tmp_path / "x.cbz", "Made-Up Comic", "", ComicFormat())
    desk = ReaderDesk(tmp_path / "bookmarks.json", [comic])

    assert desk.reply_to("read made-up comic") == ["This is a comic, which I cannot read aloud."]


def test_read_says_that_a_format_needs_calibre(tmp_path):
    path = tmp_path / "x.lit"
    path.write_bytes(b"made up")
    book_format = ConvertedFormat(tmp_path / "converted", find_converter=lambda: None)
    desk = ReaderDesk(tmp_path / "bookmarks.json", [Book(path, "Old Format", "", book_format)])

    assert desk.reply_to("read old format") == [NEEDS_CALIBRE]


@pytest.mark.parametrize("choice", ["the second one", "two", "Voyage home", "The one by Ben."])
def test_read_asks_which_book_when_several_match(tmp_path, choice):
    desk = ReaderDesk(tmp_path / "bookmarks.json", [VOYAGE, VOYAGE_HOME])

    assert desk.reply_to("read voyage") == [
        "Which one: The Made-Up Voyage by Ada Example or The Voyage Home by Ben Sample?"
    ]
    assert desk.reply_to(choice) == []
    assert desk.read(2) == ["The Voyage Home.", "Back."]


def test_read_names_at_most_three_of_many_books(tmp_path):
    books = [made_up_book(f"Island {name}", "", {"X": ["Hi."]}) for name in ("A", "B", "C", "D")]
    desk = ReaderDesk(tmp_path / "bookmarks.json", books)

    assert desk.reply_to("read island") == [
        "4 books match, such as Island A, Island B and Island C. Which one?"
    ]
    assert desk.reply_to("no") == ["Okay."]


# Going on


def test_continue_reading_goes_on_after_a_restart(desk):
    desk.start_voyage(sentences_read=4)
    desk.reply_to("stop")
    desk.start_again()

    assert desk.reply_to("Continue reading.") == []

    assert desk.read(1) == ["Five."]


@pytest.mark.parametrize("command", ["pause", "stop"])
def test_after_more_than_an_hour_the_reading_starts_two_sentences_earlier(desk, command):
    desk.start_voyage(sentences_read=4)
    desk.reply_to(command)
    desk.wall_clock.now += 60 * 60 + 1

    desk.reply_to("continue reading")

    assert desk.read(1) == ["Three."]


def test_after_an_hour_or_less_the_reading_starts_at_the_place(desk):
    desk.start_voyage(sentences_read=4)
    desk.reply_to("stop")
    desk.wall_clock.now += 60 * 60

    desk.reply_to("continue reading")

    assert desk.read(1) == ["Five."]


def test_continue_reading_without_a_last_book_says_so(desk):
    assert desk.reply_to("continue reading") == ["There is no last book."]


def test_continue_reading_says_when_the_last_book_is_gone(desk):
    Bookmarks(desk.bookmarks_path).keep(VOYAGE_HOME.path, Place(0, 0), left_at=0.0)
    desk.start_again()

    assert desk.reply_to("continue reading") == ["I can't find that book."]


def test_a_finished_book_is_not_continued_but_can_be_read_again(desk):
    desk.start_voyage(sentences_read=0)
    desk.reply_to("chapter 3")
    assert desk.read(99) == ["The Island.", "Eight.", "Nine.", "Ten.", "The end."]

    assert desk.reply_to("continue reading") == ["That book is finished."]
    assert desk.read(1) == []

    desk.reply_to("read voyage")
    assert desk.read(3) == ["The Made-Up Voyage.", "The Harbour.", "One."]


# Pausing


@pytest.mark.parametrize("pause", ["pause", "Wait!", "hold on", "please pause", "Pause, please."])
@pytest.mark.parametrize("go_on", ["go on", "resume", "Continue.", "continue reading"])
def test_pause_and_go_on(desk, pause, go_on):
    desk.start_voyage(sentences_read=4)

    assert desk.reply_to(pause) == ["Paused."]
    assert desk.read(1) == []

    assert desk.reply_to(go_on) == []
    assert desk.read(1) == ["Five."]


@pytest.mark.parametrize("utterance", ["stop", "Stop reading.", "that's enough", "That’s enough!"])
def test_stop_stores_the_place(desk, utterance):
    desk.start_voyage(sentences_read=4)

    assert desk.reply_to(utterance) == ["Stopped."]

    assert desk.read(1) == []
    assert Bookmarks(desk.bookmarks_path).of(VOYAGE.path).place == Place(0, 4)


# Moving. Four sentences are read, so "Five." comes next.


@pytest.mark.parametrize(
    ("utterance", "next_texts"),
    [
        ("back", ["Four."]),
        ("Go back.", ["Four."]),
        ("again", ["Four."]),
        ("repeat that, please", ["Four."]),
        ("back 2 sentences", ["Three."]),
        ("Back two sentences!", ["Three."]),
        ("go back three sentences", ["Two."]),
        ("one sentence back", ["Four."]),
        ("3 sentences back", ["Two."]),
        ("back twenty sentences", ["The Harbour.", "One."]),
        ("back a paragraph", ["The Harbour.", "One."]),
        ("last paragraph again", ["The Harbour.", "One."]),
        ("skip", ["Five."]),
        ("next sentence", ["Five."]),
        ("skip 1 sentence", ["Five."]),
        ("skip two sentences", ["The Sea.", "Six."]),
        ("skip 3 sentences", ["Seven."]),
        ("next chapter", ["The Sea.", "Six."]),
        ("chapter 3", ["The Island.", "Eight."]),
        ("Chapter three.", ["The Island.", "Eight."]),
        ("start of the chapter", ["The Harbour.", "One."]),
        ("restart the chapter", ["The Harbour.", "One."]),
    ],
)
def test_moving_commands_are_silent_and_go_on_at_the_new_place(desk, utterance, next_texts):
    desk.start_voyage(sentences_read=4)

    assert desk.reply_to(utterance) == []

    assert desk.read(len(next_texts)) == next_texts


def test_next_sentence_after_a_heading_does_not_repeat_the_heading(desk):
    desk.start_voyage(sentences_read=0)

    desk.reply_to("next sentence")

    assert desk.read(1) == ["One."]


@pytest.mark.parametrize(
    ("utterance", "next_texts"),
    [
        ("next chapter", ["The Island.", "Eight."]),
        ("restart the chapter", ["The Sea.", "Six."]),
        ("previous chapter", ["The Harbour.", "One."]),
    ],
)
def test_after_its_last_sentence_a_chapter_is_still_the_current_one(desk, utterance, next_texts):
    desk.start_voyage(sentences_read=0)
    desk.reply_to("chapter 2")
    assert desk.read(3) == ["The Sea.", "Six.", "Seven."]

    assert desk.reply_to(utterance) == []

    assert desk.read(2) == next_texts


def test_a_moving_command_wakes_a_paused_book(desk):
    desk.start_voyage(sentences_read=4)
    desk.reply_to("pause")

    desk.reply_to("back")

    assert desk.read(1) == ["Four."]


def test_previous_chapter(desk):
    desk.start_voyage(sentences_read=0)
    desk.reply_to("chapter 3")

    assert desk.reply_to("previous chapter") == []

    assert desk.read(2) == ["The Sea.", "Six."]


@pytest.mark.parametrize(
    ("chapter", "utterance", "reply", "next_text"),
    [
        (1, "previous chapter", "This is the first chapter.", "One."),
        (3, "next chapter", "This is the last chapter.", "Eight."),
        (3, "chapter 9", "There is no such chapter.", "Eight."),
    ],
)
def test_a_missing_chapter_keeps_the_place(desk, chapter, utterance, reply, next_text):
    desk.start_voyage(sentences_read=0)
    desk.reply_to(f"chapter {chapter}")
    desk.read(1)

    assert desk.reply_to(utterance) == [reply]

    assert desk.read(1) == [next_text]


def test_skipping_past_the_last_sentence_ends_the_book(desk):
    desk.start_voyage(sentences_read=4)

    desk.reply_to("skip twenty sentences")

    assert desk.read(9) == ["The end."]


@pytest.mark.parametrize("utterance", ["start over", "From the beginning."])
def test_start_over_needs_a_yes(desk, utterance):
    desk.start_voyage(sentences_read=4)

    assert desk.reply_to(utterance) == ["Start from the beginning?"]
    assert desk.read(1) == []

    assert desk.reply_to("yes") == []
    assert desk.read(2) == ["The Harbour.", "One."]


def test_start_over_with_a_no_keeps_the_place(desk):
    desk.start_voyage(sentences_read=4)
    desk.reply_to("start over")

    assert desk.reply_to("no") == ["Okay."]

    assert desk.read(1) == ["Five."]


def test_something_else_than_an_answer_drops_the_question(desk):
    desk.start_voyage(sentences_read=4)
    desk.reply_to("start over")

    assert not desk.reflex.handle("how is the build?")

    assert not desk.reflex.handle("yes")
    assert desk.read(1) == ["Five."]


# Questions


@pytest.mark.parametrize(
    ("utterance", "reply"),
    [
        ("where are we", "The Made-Up Voyage, The Harbour, 80 percent."),
        ("Where am I?", "The Made-Up Voyage, The Harbour, 80 percent."),
        ("what are we reading?", "The Made-Up Voyage by Ada Example."),
        ("how long is this chapter", "Less than a minute."),
        ("how much is left?", "Less than a minute."),
        ("read slower", "No effect in text yet."),
        ("read faster", "No effect in text yet."),
        ("bookmark this", "Bookmark set."),
        ("remember this place", "Bookmark set."),
    ],
)
def test_questions_are_answered_and_keep_the_place(desk, utterance, reply):
    desk.start_voyage(sentences_read=4)

    assert desk.reply_to(utterance) == [reply]

    assert desk.read(1) == ["Five."]


def test_the_next_chapter_begins_with_its_heading(desk):
    desk.start_voyage(sentences_read=5)
    assert desk.reply_to("where are we") == ["The Made-Up Voyage, The Harbour, 100 percent."]

    assert desk.read(1) == ["The Sea."]

    assert desk.reply_to("where are we") == ["The Made-Up Voyage, The Sea, 0 percent."]


def test_how_much_is_left_counts_150_words_a_minute(tmp_path):
    book = made_up_book("Long", "", {"The Row": ["Again it goes. " * 100]})
    desk = ReaderDesk(tmp_path / "bookmarks.json", [book])
    desk.reply_to("read long")

    assert desk.reply_to("how much is left") == ["About 2 minutes."]


def test_the_speed_is_kept(desk):
    desk.reply_to("read slower")
    desk.reply_to("read slower")
    desk.reply_to("read faster")

    assert Bookmarks(desk.bookmarks_path).speed_in_percent == 90


def test_go_to_my_bookmark_takes_the_newest_mark(desk):
    desk.start_voyage(sentences_read=1)
    desk.reply_to("bookmark this")
    desk.read(3)
    desk.reply_to("bookmark this")
    desk.reply_to("chapter 3")

    assert desk.reply_to("go to my bookmark") == []

    assert desk.read(1) == ["Five."]
    mark = Bookmarks(desk.bookmarks_path).newest_mark
    assert mark.name == "The Made-Up Voyage, The Harbour"
    assert mark.place == Place(0, 4)


def test_go_to_my_bookmark_without_one_says_so(desk):
    desk.start_voyage(sentences_read=1)

    assert desk.reply_to("go to my bookmark") == ["There is no bookmark."]


# What is no command


def test_an_utterance_that_is_no_command_pauses_the_reading_and_is_left_to_the_brain(desk):
    desk.start_voyage(sentences_read=4)

    assert not desk.reflex.handle("how is the build?")

    assert desk.reader.read_next() == pytest.approx(3)
    assert desk.read(1) == ["Five."]


@pytest.mark.parametrize(
    "utterance",
    ["stop the build", "go back to the last session", "back some sentences", "chapter list", "?"],
)
def test_a_command_must_be_the_whole_utterance(desk, utterance):
    desk.start_voyage(sentences_read=4)

    assert not desk.reflex.handle(utterance)


@pytest.mark.parametrize(
    "utterance",
    ["pause", "stop", "back", "go on", "continue", "next chapter", "where are we", "chapter 3"],
)
def test_without_an_active_book_the_other_commands_are_left_to_the_brain(desk, utterance):
    assert not desk.reflex.handle(utterance)

    desk.start_voyage(sentences_read=1)
    desk.reply_to("stop")

    assert not desk.reflex.handle(utterance)

import threading

import pytest

from books.made_up_books import VOYAGE, ReaderDesk, made_up_book
from fakes import FakeBrain, FakeSpeaker
from jarvia.books.bookmarks import Bookmarks, Place
from jarvia.books.reader import InterruptingBrain, InterruptingSpeaker, Reader

LONG_BOOK = made_up_book("Long", "", {"The Row": [" ".join(["Again it goes."] * 25)]})


@pytest.fixture
def desk(tmp_path):
    return ReaderDesk(tmp_path / "bookmarks.json")


def test_reads_each_sentence_and_the_title_of_each_chapter_until_the_end(desk):
    desk.reader.open(VOYAGE)
    desk.reader.go_on()

    assert desk.read(99) == [
        "The Harbour.",
        "One.",
        "Two.",
        "Three.",
        "Four.",
        "Five.",
        "The Sea.",
        "Six.",
        "Seven.",
        "The Island.",
        "Eight.",
        "Nine.",
        "Ten.",
        "The end.",
    ]
    assert not desk.reader.is_active


def test_a_heading_that_the_chapter_repeats_is_said_once(tmp_path):
    book = made_up_book("Echo", "", {"The Start": ["The Start", "Hello there."]})
    desk = ReaderDesk(tmp_path / "bookmarks.json", [book])
    desk.reader.open(book)
    desk.reader.go_on()

    assert desk.read(2) == ["The Start", "Hello there."]


def test_waits_as_long_as_a_voice_needs_for_the_sentence(tmp_path):
    book = made_up_book("Slow", "", {"S": ["This made up sentence holds ten words in one row."]})
    desk = ReaderDesk(tmp_path / "bookmarks.json", [book])
    desk.reader.open(book)
    desk.reader.go_on()
    desk.read(1)

    assert desk.reader.read_next() == pytest.approx(4)


def test_an_open_book_is_silent_until_it_goes_on(desk):
    desk.reader.open(VOYAGE)

    assert desk.reader.read_next() is None
    assert desk.speaker.spoken == []


def test_holds_the_speaking_lock_for_each_sentence_only(tmp_path):
    speaking = threading.Lock()
    lock_was_held = []

    class LockWatchingSpeaker(FakeSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            lock_was_held.append(speaking.locked())

    reader = Reader(LockWatchingSpeaker(), speaking, Bookmarks(tmp_path / "bookmarks.json"))
    reader.open(VOYAGE)
    reader.go_on()
    reader.read_next()

    assert lock_was_held == [True]
    assert not speaking.locked()


def test_the_place_is_stored_after_every_tenth_sentence(desk):
    desk.reader.open(LONG_BOOK)
    desk.reader.go_on()

    desk.read(1 + 9)
    assert Bookmarks(desk.bookmarks_path).of(LONG_BOOK.path) is None

    desk.read(1)
    assert Bookmarks(desk.bookmarks_path).of(LONG_BOOK.path).place == Place(0, 10)


@pytest.mark.parametrize("end_reading", [Reader.pause, Reader.stop])
def test_the_place_is_stored_at_a_pause_and_at_a_stop(desk, end_reading):
    desk.reader.open(VOYAGE)
    desk.reader.go_on()
    desk.read(1 + 4)

    end_reading(desk.reader)

    assert Bookmarks(desk.bookmarks_path).of(VOYAGE.path).place == Place(0, 4)
    assert desk.read(1) == []


def test_a_notice_pauses_the_reading_which_goes_on_three_seconds_later(desk):
    waits_during_the_notice = []

    class NoticeSpeaker(FakeSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            waits_during_the_notice.append(desk.reader.read_next())

    desk.reader.open(VOYAGE)
    desk.reader.go_on()
    desk.read(2)

    InterruptingSpeaker(NoticeSpeaker(), desk.reader).say("The build is done.")

    assert waits_during_the_notice == [None]
    assert desk.reader.read_next() == pytest.approx(3)
    desk.clock.now += 2.9
    assert desk.reader.read_next() == pytest.approx(0.1)
    desk.clock.now += 0.2
    assert desk.read(1) == ["Two."]


def test_an_answer_pauses_the_reading_from_the_question_to_its_end(desk):
    desk.reader.open(VOYAGE)
    desk.reader.go_on()
    desk.read(2)

    answer = InterruptingBrain(FakeBrain([["It is ", "done."]]), desk.reader).ask("The build?")

    assert next(answer) == "It is "
    assert desk.reader.read_next() is None
    assert list(answer) == ["done."]
    assert desk.reader.read_next() == pytest.approx(3)


def test_a_notice_does_not_wake_a_paused_book(desk):
    desk.reader.open(VOYAGE)
    desk.reader.go_on()
    desk.read(2)
    desk.reader.pause()

    InterruptingSpeaker(FakeSpeaker(), desk.reader).say("The build is done.")

    assert desk.reader.read_next() is None


def test_a_sentence_that_waited_for_the_lock_is_not_said_after_a_pause(tmp_path):
    speaker = FakeSpeaker()

    class PausingLock:
        """Hands the lock over only after the owner has paused the reading."""

        def __enter__(self):
            reader.pause()

        def __exit__(self, *error):
            return None

    reader = Reader(speaker, PausingLock(), Bookmarks(tmp_path / "bookmarks.json"))
    reader.open(VOYAGE)
    reader.go_on()

    assert reader.read_next() is None
    assert speaker.spoken == []


def test_the_thread_reads_and_closing_it_stores_the_place(tmp_path):
    has_spoken = threading.Event()

    class SignallingSpeaker(FakeSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            has_spoken.set()

    path = tmp_path / "bookmarks.json"
    speaker = SignallingSpeaker()
    reader = Reader(speaker, threading.Lock(), Bookmarks(path))
    reader.start()
    reader.open(VOYAGE)
    reader.go_on_from_title()

    assert has_spoken.wait(5)
    reader.close()

    assert speaker.spoken == ["The Made-Up Voyage."]
    assert Bookmarks(path).last_book == VOYAGE.path


def test_a_failing_speaker_pauses_the_reading_and_the_thread_lives_on(tmp_path, caplog):
    has_paused = threading.Event()
    has_spoken = threading.Event()

    class OnceBrokenSpeaker(FakeSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            if len(self.spoken) == 1:
                raise OSError("made-up speaker failure")
            has_spoken.set()

    class WatchedReader(Reader):
        def pause(self):
            super().pause()
            has_paused.set()

    speaker = OnceBrokenSpeaker()
    reader = WatchedReader(speaker, threading.Lock(), Bookmarks(tmp_path / "bookmarks.json"))
    reader.start()
    reader.open(VOYAGE)
    reader.go_on()
    assert has_paused.wait(5)
    assert "reading_failed" in caplog.text

    reader.go_on()

    assert has_spoken.wait(5)
    reader.close()
    assert speaker.spoken == ["The Harbour.", "One."]

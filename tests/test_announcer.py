import logging
import queue
import threading

import pytest

from fakes import FakeNoticeSource
from jarvia import announcer as announcer_module
from jarvia.announcer import Announcer
from jarvia.mood import Mood


class QueueSpeaker:
    """Hands what it says to the test, which can wait for it."""

    def __init__(self):
        self.spoken = queue.Queue()
        self.moods = queue.Queue()

    def say(self, text, mood=None):
        self.spoken.put(text)
        self.moods.put(mood)


@pytest.fixture
def speaking():
    return threading.Lock()


@pytest.fixture
def start_announcer(speaking, monkeypatch):
    monkeypatch.setattr(announcer_module, "_CHECK_INTERVAL_SECONDS", 0.01)
    started_announcers = []

    def start(source, speaker):
        announcer = Announcer(source, speaker, speaking)
        announcer.start()
        started_announcers.append(announcer)
        return announcer

    yield start
    for announcer in started_announcers:
        announcer.stop()


def test_speaks_the_notices_in_order(start_announcer):
    source = FakeNoticeSource(["One.", "Two."])
    speaker = QueueSpeaker()

    start_announcer(source, speaker)
    source.add("Three.")

    assert [speaker.spoken.get(timeout=5) for _ in range(3)] == ["One.", "Two.", "Three."]


def test_waits_while_another_thread_speaks(start_announcer, speaking):
    speaker = QueueSpeaker()

    with speaking:
        start_announcer(FakeNoticeSource(["The build is done."]), speaker)
        with pytest.raises(queue.Empty):
            speaker.spoken.get(timeout=0.05)

    assert speaker.spoken.get(timeout=5) == "The build is done."


def test_holds_the_lock_while_it_speaks(start_announcer, speaking):
    lock_states = queue.Queue()

    class LockWatchingSpeaker:
        def say(self, text, mood=None):
            lock_states.put(speaking.locked())

    start_announcer(FakeNoticeSource(["The build is done."]), LockWatchingSpeaker())

    assert lock_states.get(timeout=5) is True


def test_a_speaker_error_is_logged_without_the_notice_and_the_next_one_is_spoken(
    start_announcer, caplog
):
    class SpeakerThatFailsOnce(QueueSpeaker):
        has_failed = False

        def say(self, text, mood=None):
            if not self.has_failed:
                self.has_failed = True
                raise OSError("made-up speaker failure")
            super().say(text)

    speaker = SpeakerThatFailsOnce()

    start_announcer(FakeNoticeSource(["A secret notice.", "Two."]), speaker)

    assert speaker.spoken.get(timeout=5) == "Two."
    [record] = caplog.records
    assert record.levelno == logging.ERROR
    assert "made-up speaker failure" in caplog.text
    assert "A secret notice." not in caplog.text


def test_stop_ends_the_thread(start_announcer):
    announcer = start_announcer(FakeNoticeSource([]), QueueSpeaker())

    announcer.stop()

    assert not announcer._thread.is_alive()


def test_stop_ends_a_thread_that_waits_for_the_lock_and_drops_its_notice(start_announcer, speaking):
    notice_was_taken = threading.Event()

    class WatchedSource(FakeNoticeSource):
        def next_notice(self, timeout):
            notice = super().next_notice(timeout)
            notice_was_taken.set()
            return notice

    speaker = QueueSpeaker()
    with speaking:
        announcer = start_announcer(WatchedSource(["Too late."]), speaker)
        assert notice_was_taken.wait(5)

        announcer.stop()

        assert not announcer._thread.is_alive()
    assert speaker.spoken.empty()


def test_a_marked_notice_is_said_sentence_by_sentence_without_its_marks(start_announcer):
    speaker = QueueSpeaker()

    start_announcer(FakeNoticeSource(["The job ended. [grave] Two tests failed."]), speaker)

    assert [speaker.spoken.get(timeout=5) for _ in range(2)] == [
        "The job ended.",
        "Two tests failed.",
    ]
    assert [speaker.moods.get(timeout=5) for _ in range(2)] == [Mood.PLAIN, Mood.GRAVE]


def test_a_notice_without_a_mark_is_said_in_one_piece(start_announcer):
    speaker = QueueSpeaker()

    start_announcer(FakeNoticeSource(["The job ended. All tests pass."]), speaker)

    assert speaker.spoken.get(timeout=5) == "The job ended. All tests pass."

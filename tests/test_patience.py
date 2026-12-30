import math
import threading
import time

import pytest

from jarvia.patience import with_acknowledgement

SHORT_WAIT = 0.02
# Long enough that a test which wrongly waits for it fails on its result, not by hanging.
LONG_WAIT = 5


def test_a_fast_answer_gets_no_acknowledgement():
    events = []

    for piece in with_acknowledgement(
        iter(["one", "two", "three"]), LONG_WAIT, lambda: events.append("acknowledged")
    ):
        events.append(piece)

    assert events == ["one", "two", "three"]


def test_a_slow_answer_gets_one_acknowledgement_before_the_first_piece():
    events = []
    acknowledged = threading.Event()

    def slow_pieces():
        assert acknowledged.wait(LONG_WAIT)
        yield "one"
        yield "two"

    def acknowledge():
        events.append("acknowledged")
        acknowledged.set()

    for piece in with_acknowledgement(slow_pieces(), SHORT_WAIT, acknowledge):
        events.append(piece)

    assert events == ["acknowledged", "one", "two"]


def test_a_pause_after_the_first_piece_gets_no_acknowledgement():
    events = []
    first_piece_was_read = threading.Event()
    # Longer than SHORT_WAIT, so the first piece also arrives in time on a busy machine.
    wait = 0.2

    def pieces_with_a_pause():
        yield "one"
        assert first_piece_was_read.wait(LONG_WAIT)
        time.sleep(wait * 1.5)
        yield "two"

    for piece in with_acknowledgement(
        pieces_with_a_pause(), wait, lambda: events.append("acknowledged")
    ):
        events.append(piece)
        first_piece_was_read.set()

    assert events == ["one", "two"]


@pytest.mark.parametrize("pieces_before_the_failure", [[], ["one", "two"]])
def test_an_exception_is_raised_after_the_pieces_that_came_before_it(pieces_before_the_failure):
    failure = RuntimeError("made-up failure")
    received_pieces = []

    def failing_pieces():
        yield from pieces_before_the_failure
        raise failure

    with pytest.raises(RuntimeError) as error_info:
        for piece in with_acknowledgement(failing_pieces(), LONG_WAIT, lambda: None):
            received_pieces.append(piece)

    assert error_info.value is failure
    assert received_pieces == pieces_before_the_failure


def test_the_pieces_are_read_in_a_daemon_thread_that_ends_with_them():
    reading_threads = []

    def pieces():
        reading_threads.append(threading.current_thread())
        yield "one"

    assert list(with_acknowledgement(pieces(), LONG_WAIT, lambda: None)) == ["one"]

    [reading_thread] = reading_threads
    assert reading_thread is not threading.current_thread()
    assert reading_thread.daemon
    reading_thread.join(LONG_WAIT)
    assert not reading_thread.is_alive()


def test_an_endless_wait_never_acknowledges():
    def slow_pieces():
        # Python only looks at the length of the wait when it really has to wait.
        time.sleep(SHORT_WAIT)
        yield "one"

    assert list(with_acknowledgement(slow_pieces(), math.inf, pytest.fail)) == ["one"]

import json

import pytest

from jarvia.waits import (
    Wait,
    WaitWatch,
    clear_waits,
    end_wait,
    open_waits,
    start_wait,
    waiting_line,
)


class FakeClock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "waits"


@pytest.fixture
def clock():
    return FakeClock()


def start_wait_at(folder, session_name, started_at):
    """A wait as `start_wait` writes it, with a start time that the test chooses."""
    folder.mkdir(exist_ok=True)
    path = folder / f"{session_name}.json"
    path.write_text(json.dumps({"session": session_name, "started_at": started_at, "asked": False}))


def all_notices(watch):
    notices = []
    while (notice := watch.next_notice(0)) is not None:
        notices.append(notice)
    return notices


def test_a_started_wait_is_open(folder):
    start_wait(folder, "alpha")

    [wait] = open_waits(folder)

    assert wait.session_name == "alpha"
    assert wait.asked is False


def test_an_ended_wait_is_gone(folder):
    start_wait(folder, "alpha")

    end_wait(folder, "alpha")

    assert open_waits(folder) == []


def test_ending_a_wait_that_does_not_exist_is_no_error(folder):
    end_wait(folder, "alpha")

    assert open_waits(folder) == []


def test_clearing_ends_all_waits(folder):
    start_wait(folder, "alpha")
    start_wait(folder, "beta")

    clear_waits(folder)

    assert open_waits(folder) == []


def test_clearing_a_missing_folder_is_no_error(folder):
    clear_waits(folder)

    assert open_waits(folder) == []


def test_waits_are_listed_the_oldest_first(folder):
    start_wait_at(folder, "beta", 200.0)
    start_wait_at(folder, "alpha", 300.0)
    start_wait_at(folder, "gamma", 100.0)

    assert [wait.session_name for wait in open_waits(folder)] == ["gamma", "beta", "alpha"]


def test_a_second_start_starts_the_time_again(folder):
    start_wait_at(folder, "alpha", 100.0)

    start_wait(folder, "alpha")

    [wait] = open_waits(folder)
    assert wait.started_at > 100.0


def test_a_session_name_with_a_slash_and_spaces_gets_a_safe_file_name(folder):
    start_wait(folder, "team/alpha one")

    assert [path.name for path in folder.iterdir()] == ["team_alpha_one.json"]
    assert open_waits(folder)[0].session_name == "team/alpha one"
    end_wait(folder, "team/alpha one")
    assert open_waits(folder) == []


@pytest.mark.parametrize(
    ("seconds", "line"),
    [(20, "Waiting for alpha, less than 1 min"), (180, "Waiting for alpha, 3 min")],
)
def test_waiting_line(seconds, line):
    assert waiting_line(Wait("alpha", 1000.0, asked=False), 1000.0 + seconds) == line


def test_no_update_before_the_interval(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock)

    clock.now += 119

    assert all_notices(watch) == []


def test_one_update_per_interval(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock)

    clock.now += 120
    first = all_notices(watch)
    clock.now += 60
    between = all_notices(watch)
    clock.now += 60
    second = all_notices(watch)

    assert first == ["Still waiting for alpha, 2 minutes now."]
    assert between == []
    assert second == ["Still waiting for alpha, 4 minutes now."]


def test_the_question_comes_once_after_the_limit_and_no_update_after_it(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock)

    clock.now += 900
    at_the_limit = all_notices(watch)
    clock.now += 600
    later = all_notices(watch)

    assert at_the_limit == ["No answer from alpha after 15 minutes. Shall I keep waiting?"]
    assert later == []
    assert open_waits(folder)[0].asked is True


def test_a_new_watch_does_not_ask_again_after_the_question(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    clock.now += 900
    all_notices(WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock))

    again = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock)

    assert all_notices(again) == []


def test_the_question_comes_once_when_the_wait_file_cannot_be_written(folder, clock, monkeypatch):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock)

    def failing_write(*arguments):
        raise OSError("read-only folder")

    monkeypatch.setattr("jarvia.waits._write_wait", failing_write)
    clock.now += 900
    at_the_limit = all_notices(watch)
    clock.now += 2
    later = all_notices(watch)

    assert at_the_limit == ["No answer from alpha after 15 minutes. Shall I keep waiting?"]
    assert later == []


def test_updates_are_off_with_zero(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=0, ask_after_seconds=900, clock=clock)

    clock.now += 600

    assert all_notices(watch) == []


def test_the_question_is_off_with_zero(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=600, ask_after_seconds=0, clock=clock)

    clock.now += 3600

    assert all_notices(watch) == ["Still waiting for alpha, 60 minutes now."]
    assert open_waits(folder)[0].asked is False


def test_two_sessions_get_their_own_updates(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    start_wait_at(folder, "beta", clock.now + 60)
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=0, clock=clock)

    clock.now += 120
    first = all_notices(watch)
    clock.now += 60
    second = all_notices(watch)

    assert first == ["Still waiting for alpha, 2 minutes now."]
    assert second == ["Still waiting for beta, 2 minutes now."]


def test_an_ended_wait_gives_no_more_updates(folder, clock):
    start_wait_at(folder, "alpha", clock.now)
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=0, clock=clock)
    clock.now += 120
    all_notices(watch)

    end_wait(folder, "alpha")
    clock.now += 120

    assert all_notices(watch) == []


def test_the_folder_is_read_at_most_once_a_second(folder, clock):
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=0, clock=clock)
    all_notices(watch)
    start_wait_at(folder, "alpha", clock.now - 120)

    clock.now += 0.5
    within_the_second = all_notices(watch)
    clock.now += 0.5
    after_the_second = all_notices(watch)

    assert within_the_second == []
    assert after_the_second == ["Still waiting for alpha, 2 minutes now."]


def test_a_broken_wait_file_is_left_out(folder):
    folder.mkdir()
    (folder / "broken.json").write_text("{")
    start_wait(folder, "alpha")

    assert [wait.session_name for wait in open_waits(folder)] == ["alpha"]


def test_the_watch_honours_its_timeout(folder, clock):
    watch = WaitWatch(folder, update_every_seconds=120, ask_after_seconds=900, clock=clock)

    assert watch.next_notice(timeout=0.05) is None

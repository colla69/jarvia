"""No test here sleeps, uses the network or restarts anything. The clock is a fake."""

import logging
import threading

import pytest

from jarvia.commands import _self_update
from jarvia.notices import NoticeInbox
from jarvia.settings.update import UpdateConfig
from jarvia.update import BuildFailed, UpdateError
from jarvia.update.watcher import (
    FAILED_CHECK_LINE,
    LONGEST_WAIT_SECONDS,
    QUIET_SECONDS_BEFORE_UPDATE,
    UPDATING_LINE,
    ActivityListener,
    NewVersion,
    OwnerActivity,
    UpdateWatcher,
    report_news,
    write_news,
)

NEW_VERSION = NewVersion("abcdef0123", ("feat: speak louder",))


class FakeClock:
    """Each `sleep` moves the time on at once, and then calls `on_sleep` with the new time."""

    def __init__(self):
        self.time = 1000.0
        self.on_sleep = lambda time: None

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.time += seconds
        self.on_sleep(self.time)


class FakeSpeaker:
    def __init__(self):
        self.lines = []

    def say(self, text):
        self.lines.append(text)


class FakeBuild:
    """Returns or raises each of its results in turn, the last one again and again."""

    def __init__(self, *results):
        self.results = list(results)

    def __call__(self):
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def speaker():
    return FakeSpeaker()


@pytest.fixture
def activity(clock):
    return OwnerActivity(clock)


@pytest.fixture
def restarts():
    return []


@pytest.fixture
def news_path(tmp_path):
    return tmp_path / "news"


@pytest.fixture
def make_watcher(clock, speaker, activity, restarts, news_path):
    def make(*build_results):
        return UpdateWatcher(
            FakeBuild(*build_results),
            restarts.append,
            speaker,
            threading.Lock(),
            activity,
            news_path,
            check_every_seconds=900,
            clock=clock,
        )

    return make


def become_idle(activity, clock):
    activity.answer_ended()
    clock.time += QUIET_SECONDS_BEFORE_UPDATE


def test_nothing_new_changes_nothing(make_watcher, speaker, restarts, activity, clock):
    become_idle(activity, clock)

    make_watcher(None).check_once()

    assert speaker.lines == []
    assert restarts == []


def test_a_new_version_while_idle_is_said_written_and_restarted_into(
    make_watcher, speaker, restarts, activity, clock, news_path
):
    become_idle(activity, clock)
    started_at = clock.time

    make_watcher(NEW_VERSION).check_once()

    assert speaker.lines == [UPDATING_LINE]
    assert restarts == [NEW_VERSION]
    assert clock.time == started_at
    assert news_path.read_text() == "abcdef0123\nUpdated: feat: speak louder.\n"


def test_a_new_version_waits_for_the_answer_and_then_for_a_quiet_minute(
    make_watcher, restarts, activity, clock
):
    activity.owner_spoke()
    started_at = clock.time
    answer_ends_at = started_at + 10 * 60

    def end_the_answer_once(time):
        if time >= answer_ends_at:
            clock.on_sleep = lambda time: None
            activity.answer_ended()

    clock.on_sleep = end_the_answer_once

    make_watcher(NEW_VERSION).check_once()

    assert restarts == [NEW_VERSION]
    quiet_seconds = clock.time - answer_ends_at
    assert QUIET_SECONDS_BEFORE_UPDATE <= quiet_seconds < QUIET_SECONDS_BEFORE_UPDATE + 10


def test_the_owner_who_never_stops_talking_waits_at_most_thirty_minutes(
    make_watcher, restarts, activity, clock
):
    started_at = clock.time
    clock.on_sleep = lambda time: activity.owner_spoke()

    make_watcher(NEW_VERSION).check_once()

    assert restarts == [NEW_VERSION]
    assert LONGEST_WAIT_SECONDS <= clock.time - started_at < LONGEST_WAIT_SECONDS + 60


def test_a_failing_check_is_heard_once_per_version(make_watcher, speaker, restarts):
    watcher = make_watcher(
        BuildFailed("did not pass", "aaaaaaaaaa"),
        BuildFailed("did not pass", "aaaaaaaaaa"),
        BuildFailed("did not pass", "bbbbbbbbbb"),
    )

    for _ in range(3):
        watcher.check_once()

    assert speaker.lines == [FAILED_CHECK_LINE, FAILED_CHECK_LINE]
    assert restarts == []


def test_a_failing_network_is_never_heard_and_logged_once(make_watcher, speaker, restarts, caplog):
    watcher = make_watcher(UpdateError("git fetch failed: made-up network problem"))

    with caplog.at_level(logging.WARNING):
        watcher.check_once()
        watcher.check_once()

    assert speaker.lines == []
    assert restarts == []
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "made-up network problem" in warnings[0].getMessage()


def test_a_failing_restart_is_logged_and_not_tried_again(
    clock, speaker, activity, news_path, caplog
):
    def failing_restart(new_version):
        raise OSError("made-up problem")

    become_idle(activity, clock)
    watcher = UpdateWatcher(
        FakeBuild(NEW_VERSION),
        failing_restart,
        speaker,
        threading.Lock(),
        activity,
        news_path,
        900,
        clock,
    )

    watcher.check_once()
    watcher.check_once()

    assert "update_restart_failed" in caplog.text
    assert speaker.lines == [UPDATING_LINE]


@pytest.mark.parametrize(
    ("subject_lines", "sentence"),
    [
        (("feat: one", "feat: two", "fix: three"), "Updated: feat: one; feat: two; fix: three."),
        (
            ("feat: one", "feat: two", "fix: three", "docs: four", "fix: five"),
            "Updated: feat: one; feat: two; fix: three; and 2 more.",
        ),
    ],
)
def test_the_new_version_says_what_changed_once(tmp_path, news_path, subject_lines, sentence):
    write_news(news_path, NewVersion("abcdef0123", subject_lines))
    inbox_folder = tmp_path / "notices"

    report_news(news_path, "abcdef0123", inbox_folder)
    report_news(news_path, "abcdef0123", inbox_folder)

    inbox = NoticeInbox(inbox_folder)
    assert inbox.next_notice(0) == sentence
    assert inbox.next_notice(0) is None
    assert not news_path.exists()


def test_a_version_the_launcher_went_back_to_does_not_say_the_news(tmp_path, news_path):
    write_news(news_path, NEW_VERSION)
    inbox_folder = tmp_path / "notices"

    report_news(news_path, "0123456789", inbox_folder)

    assert NoticeInbox(inbox_folder).next_notice(0) is None
    assert not news_path.exists()


def test_the_owner_is_busy_from_an_utterance_until_the_next_listen(clock, activity):
    class OneUtterance:
        def next_utterance(self):
            return "made-up request"

    listener = ActivityListener(OneUtterance(), activity)
    become_idle(activity, clock)

    listener.next_utterance()
    clock.time += 2 * QUIET_SECONDS_BEFORE_UPDATE
    assert not activity.is_idle()

    activity.answer_ended()
    assert not activity.is_idle()
    clock.time += QUIET_SECONDS_BEFORE_UPDATE
    assert activity.is_idle()


def test_the_watcher_checks_again_after_each_round(speaker, activity, news_path):
    checked = threading.Event()
    rounds = []

    def build():
        rounds.append(1)
        if len(rounds) == 2:
            checked.set()
        return None

    watcher = UpdateWatcher(
        build, lambda new_version: None, speaker, threading.Lock(), activity, news_path, 0.01
    )
    watcher.start()
    try:
        assert checked.wait(1)
    finally:
        watcher.stop()


@pytest.fixture
def started_watchers(monkeypatch, layout):
    """The watchers that `updating_by_itself` starts, with a made-up installed copy."""
    started = []

    class RecordingWatcher:
        def __init__(self, *arguments):
            pass

        def start(self):
            started.append(self)

        def stop(self):
            pass

    monkeypatch.setattr(_self_update, "UpdateWatcher", RecordingWatcher)
    monkeypatch.setattr(_self_update, "installed_layout", lambda: layout)
    layout.versions.mkdir(parents=True)
    layout.launcher.write_text("")
    layout.current.symlink_to(layout.versions / "abcdef0123")
    return started


def updating(config, activity):
    return _self_update.updating_by_itself(config, FakeSpeaker(), threading.Lock(), activity)


def test_without_an_installed_copy_nothing_updates_itself(
    started_watchers, activity, monkeypatch, layout
):
    monkeypatch.setattr(_self_update, "running_version", lambda layout: "abcdef0123")
    layout.launcher.unlink()

    with updating(UpdateConfig("/made-up/jarvia", "dev"), activity):
        pass

    assert started_watchers == []


def test_a_jarvia_from_a_working_folder_never_updates_itself(started_watchers, activity):
    with updating(UpdateConfig("/made-up/jarvia", "dev"), activity):
        pass

    assert started_watchers == []


def test_the_installed_copy_does_not_update_itself_when_told_not_to(
    started_watchers, activity, monkeypatch
):
    monkeypatch.setattr(_self_update, "running_version", lambda layout: "abcdef0123")

    with updating(UpdateConfig("/made-up/jarvia", "dev", automatic=False), activity):
        pass

    assert started_watchers == []


def test_the_installed_copy_updates_itself(started_watchers, activity, monkeypatch):
    monkeypatch.setattr(_self_update, "running_version", lambda layout: "abcdef0123")

    with updating(UpdateConfig("/made-up/jarvia", "dev"), activity):
        pass

    assert len(started_watchers) == 1

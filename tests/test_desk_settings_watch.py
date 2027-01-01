import os
import threading

import pytest

from jarvia.config import load_config
from jarvia.desk.settings_watch import CHECK_EVERY_SECONDS, SettingsWatcher
from jarvia.settings.ears import EarsConfig

WAIT_SECONDS = 5


class Calls:
    def __init__(self):
        self.changed = []
        self.problems = []

    def on_changed(self, config):
        self.changed.append(config)

    def on_problem(self, message):
        self.problems.append(message)


def write_settings(path, text, modification_time_ns):
    """Write the file and give it a set time, so that no test depends on the clock."""
    path.write_text(text)
    os.utime(path, ns=(modification_time_ns, modification_time_ns))


@pytest.fixture
def calls():
    return Calls()


@pytest.fixture
def settings_path(tmp_path):
    path = tmp_path / "config.toml"
    write_settings(path, "[ears]\npause_seconds = 1.0\n", 1_000_000_000)
    return path


def watcher_of(path, calls):
    return SettingsWatcher(path, calls.on_changed, calls.on_problem)


def test_a_changed_file_gives_the_new_settings_once(settings_path, calls):
    watcher = watcher_of(settings_path, calls)
    write_settings(settings_path, "[ears]\npause_seconds = 2.5\n", 2_000_000_000)

    watcher.check()
    watcher.check()

    assert calls.changed == [load_config(settings_path)]
    assert calls.changed[0].section(EarsConfig).pause_seconds == 2.5
    assert calls.problems == []


def test_an_unchanged_file_gives_nothing(settings_path, calls):
    watcher = watcher_of(settings_path, calls)

    watcher.check()

    assert calls.changed == []
    assert calls.problems == []


def test_a_file_that_does_not_load_is_a_problem_once_and_a_later_good_file_counts(
    settings_path, calls
):
    watcher = watcher_of(settings_path, calls)
    write_settings(settings_path, "[ears\npause_seconds = ", 2_000_000_000)

    watcher.check()
    watcher.check()

    assert calls.changed == []
    assert len(calls.problems) == 1
    assert "not valid TOML" in calls.problems[0]

    write_settings(settings_path, "[ears]\npause_seconds = 3.0\n", 3_000_000_000)
    watcher.check()

    assert [config.section(EarsConfig).pause_seconds for config in calls.changed] == [3.0]


def test_a_missing_file_gives_nothing(settings_path, calls):
    watcher = watcher_of(settings_path, calls)
    settings_path.unlink()

    watcher.check()

    assert calls.changed == []
    assert calls.problems == []


def test_the_thread_checks_after_each_wait_until_it_is_stopped(settings_path, calls):
    waits = []
    checked_a_change = threading.Event()

    def fake_sleep(seconds):
        waits.append(seconds)
        if len(waits) == 1:
            write_settings(settings_path, "[ears]\npause_seconds = 2.0\n", 2_000_000_000)
        if len(waits) == 2:
            checked_a_change.set()
            watcher.stop()

    watcher = SettingsWatcher(settings_path, calls.on_changed, calls.on_problem, sleep=fake_sleep)
    watcher.start()
    watcher.join(WAIT_SECONDS)

    assert checked_a_change.is_set()
    assert waits == [CHECK_EVERY_SECONDS, CHECK_EVERY_SECONDS]
    assert len(calls.changed) == 1

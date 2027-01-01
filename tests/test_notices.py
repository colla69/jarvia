import logging
import os
import re

import pytest

from fakes import FakeNoticeSource
from jarvia.notices import NoticeInbox, SeveralSources, write_notice

SHORT_WAIT_SECONDS = 0.02


class FailingSource:
    """Raises on each question while `is_broken` is true, then has nothing to say."""

    def __init__(self) -> None:
        self.is_broken = True

    def next_notice(self, timeout: float) -> str | None:
        if self.is_broken:
            raise RuntimeError("made-up problem")
        return None


@pytest.fixture
def log_path(tmp_path):
    return tmp_path / "notices.log"


@pytest.fixture
def inbox_folder(tmp_path):
    return tmp_path / "notices"


@pytest.fixture
def inbox(inbox_folder):
    inbox_folder.mkdir()
    return NoticeInbox(inbox_folder)


def add_file(folder, name, text, change_time=1):
    path = folder / name
    path.write_text(text)
    os.utime(path, (change_time, change_time))
    return path


def notices_until_silence(source):
    notices = []
    while (notice := source.next_notice(0)) is not None:
        notices.append(notice)
    return notices


def error_records(caplog):
    return [record for record in caplog.records if record.levelno == logging.ERROR]


def test_two_sources_that_both_have_notices_take_turns(log_path):
    first = FakeNoticeSource(["first 1", "first 2", "first 3"])
    second = FakeNoticeSource(["second 1", "second 2"])

    notices = notices_until_silence(SeveralSources([first, second], log_path))

    assert notices == ["first 1", "second 1", "first 2", "second 2", "first 3"]


def test_several_sources_give_none_after_the_timeout(log_path):
    sources = SeveralSources([FakeNoticeSource([]), FakeNoticeSource([])], log_path)

    assert sources.next_notice(SHORT_WAIT_SECONDS) is None
    assert not log_path.exists()


def test_a_notice_that_comes_during_the_wait_is_heard(log_path):
    class LateSource:
        looks = 0

        def next_notice(self, timeout):
            self.looks += 1
            return "late" if self.looks == 2 else None

    assert SeveralSources([LateSource()], log_path).next_notice(SHORT_WAIT_SECONDS) == "late"


def test_a_source_that_raises_is_logged_and_the_others_are_heard(log_path, caplog):
    sources = SeveralSources([FailingSource(), FakeNoticeSource(["one", "two"])], log_path)

    assert notices_until_silence(sources) == ["one", "two"]

    assert len(error_records(caplog)) == 1


def test_a_source_that_fails_again_after_it_worked_is_logged_again(log_path, caplog):
    source = FailingSource()
    sources = SeveralSources([source], log_path)

    for is_broken in [True, False, True]:
        source.is_broken = is_broken
        sources.next_notice(0)

    assert len(error_records(caplog)) == 2


def test_each_notice_is_one_line_with_date_and_time_in_the_log(log_path):
    sources = SeveralSources([FakeNoticeSource(["The build\nis done.", "Grüße"])], log_path)

    assert notices_until_silence(sources) == ["The build\nis done.", "Grüße"]

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d The build is done\.", lines[0])
    assert lines[1].endswith(" Grüße")


def test_a_notice_is_heard_when_the_log_cannot_be_written(tmp_path, caplog):
    sources = SeveralSources([FakeNoticeSource(["private text"])], tmp_path / "gone" / "log")

    assert sources.next_notice(0) == "private text"

    assert len(error_records(caplog)) == 1
    assert "private text" not in caplog.text


def test_several_sources_calls_record_with_the_source(log_path):
    first = FakeNoticeSource(["one"])
    second = FakeNoticeSource(["two"])
    recorded = []
    sources = SeveralSources(
        [first, second], log_path, lambda source, notice: recorded.append((source, notice))
    )

    assert notices_until_silence(sources) == ["one", "two"]

    assert recorded == [(first, "one"), (second, "two")]


def test_a_failing_record_does_not_lose_the_notice(log_path, caplog):
    def failing_record(source, notice):
        raise OSError("made-up problem")

    sources = SeveralSources([FakeNoticeSource(["one"])], log_path, failing_record)

    assert sources.next_notice(0) == "one"

    assert [record.message for record in error_records(caplog)] == ["notice_not_recorded"]
    assert log_path.read_text(encoding="utf-8").endswith(" one\n")


def test_the_inbox_creates_its_folder(inbox_folder):
    assert NoticeInbox(inbox_folder).next_notice(0) is None

    assert inbox_folder.is_dir()


def test_the_inbox_does_not_create_the_helper_folder(tmp_path, caplog):
    inbox = NoticeInbox(tmp_path / "helper" / "notices")

    assert inbox.next_notice(0) is None
    assert inbox.next_notice(0) is None

    assert not (tmp_path / "helper").exists()
    assert len(error_records(caplog)) == 1


def test_the_inbox_takes_files_by_change_time_and_deletes_them(inbox, inbox_folder):
    add_file(inbox_folder, "a.txt", "newest", change_time=30)
    add_file(inbox_folder, "b.txt", "oldest", change_time=10)
    add_file(inbox_folder, "c.txt", "middle", change_time=20)

    assert notices_until_silence(inbox) == ["oldest", "middle", "newest"]

    assert list(inbox_folder.iterdir()) == []


def test_the_inbox_collapses_whitespace_and_cuts_long_texts(inbox, inbox_folder):
    add_file(inbox_folder, "a.txt", "  The build\n\n is\tdone. \n", change_time=1)
    add_file(inbox_folder, "b.txt", "x" * 501, change_time=2)

    assert notices_until_silence(inbox) == ["The build is done.", "x" * 500]


def test_the_inbox_deletes_an_empty_file_without_a_notice(inbox, inbox_folder):
    add_file(inbox_folder, "a.txt", " \n", change_time=1)
    add_file(inbox_folder, "b.txt", "hello", change_time=2)

    assert inbox.next_notice(0) == "hello"

    assert list(inbox_folder.iterdir()) == []


def test_the_inbox_leaves_other_files_alone(inbox, inbox_folder):
    unfinished = add_file(inbox_folder, "a.tmp", "half a te")

    assert inbox.next_notice(0) is None

    assert unfinished.exists()


def test_a_file_that_cannot_be_read_is_logged_once_and_skipped(inbox, inbox_folder, caplog):
    # A folder cannot be read as a file, not even by root.
    (inbox_folder / "a.txt").mkdir()
    add_file(inbox_folder, "b.txt", "hello", change_time=2**33)

    assert notices_until_silence(inbox) == ["hello"]

    assert len(error_records(caplog)) == 1
    assert "a.txt" in caplog.text


def test_a_file_that_cannot_be_deleted_is_logged_once_without_its_text(
    inbox, inbox_folder, monkeypatch, caplog
):
    def refuse(path, missing_ok=False):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr("pathlib.Path.unlink", refuse)
    add_file(inbox_folder, "a.txt", "private text")

    assert inbox.next_notice(0) is None
    assert inbox.next_notice(0) is None

    assert len(error_records(caplog)) == 1
    assert "private text" not in caplog.text


def test_the_inbox_survives_bytes_that_are_not_text(inbox, inbox_folder):
    (inbox_folder / "a.txt").write_bytes(b"caf\xff")

    assert inbox.next_notice(0) == "caf\ufffd"


def test_written_notices_reach_the_inbox_in_order(inbox_folder):
    texts = [f"notice {number}" for number in range(20)]
    for text in texts:
        write_notice(inbox_folder, text)

    assert {path.suffix for path in inbox_folder.iterdir()} == {".txt"}
    assert notices_until_silence(NoticeInbox(inbox_folder)) == texts


def test_a_notice_with_a_damaged_character_can_be_written(inbox_folder):
    # Python hands over an argument that is not valid UTF-8 like this.
    write_notice(inbox_folder, "caf\udcff")

    assert NoticeInbox(inbox_folder).next_notice(0) == "caf?"

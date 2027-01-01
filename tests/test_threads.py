import logging
from datetime import datetime, timedelta

import pytest

from jarvia.threads import (
    LineAuthor,
    ThreadLine,
    add_line,
    delete_thread,
    lines_of,
    remove_old_threads,
    thread_for_text,
    threads,
)

SOME_TIME = datetime(2027, 1, 1, 10, 15, 0)


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "threads"


def test_add_line_then_lines_of_returns_it(folder):
    add_line(folder, "mail", LineAuthor.NOTICE, "Two new\nmails from Ada.", now=SOME_TIME)

    assert lines_of(folder, "mail", 20) == [
        ThreadLine(SOME_TIME, LineAuthor.NOTICE, "Two new mails from Ada.")
    ]


def test_lines_of_an_unknown_thread_is_empty(folder):
    assert lines_of(folder, "nothing", 20) == []


def test_threads_lists_the_newest_changed_first(folder):
    add_line(folder, "mail", LineAuthor.NOTICE, "first", now=SOME_TIME)
    add_line(folder, "updates", LineAuthor.NOTICE, "second", now=SOME_TIME + timedelta(minutes=1))
    add_line(folder, "mail", LineAuthor.JARVIA, "third", now=SOME_TIME + timedelta(minutes=2))

    found = threads(folder)

    assert [thread.title for thread in found] == ["mail", "updates"]
    assert found[0].newest_line.text == "third"
    assert found[0].line_count == 2


def test_titles_are_compared_without_case(folder):
    add_line(folder, "session Alpha", LineAuthor.NOTICE, "one", now=SOME_TIME)
    add_line(folder, "session alpha", LineAuthor.NOTICE, "two", now=SOME_TIME)

    assert [line.text for line in lines_of(folder, "SESSION ALPHA", 20)] == ["one", "two"]
    assert len(threads(folder)) == 1


def test_a_long_thread_keeps_the_last_200_lines(folder):
    for number in range(401):
        add_line(folder, "general", LineAuthor.NOTICE, f"line {number}", now=SOME_TIME)

    kept_lines = lines_of(folder, "general", 1000)

    assert len(kept_lines) == 200
    assert kept_lines[0].text == "line 201"
    assert kept_lines[-1].text == "line 400"
    assert list(folder.iterdir()) == [folder / "general.jsonl"]


def test_a_broken_line_is_skipped(folder, caplog):
    add_line(folder, "mail", LineAuthor.NOTICE, "before", now=SOME_TIME)
    with (folder / "mail.jsonl").open("a") as thread_file:
        thread_file.write("not json\n{also not\n")
    add_line(folder, "mail", LineAuthor.NOTICE, "after", now=SOME_TIME)

    with caplog.at_level(logging.WARNING):
        texts = [line.text for line in lines_of(folder, "mail", 20)]

    assert texts == ["before", "after"]
    assert [record.message.split(":")[0] for record in caplog.records] == [
        "thread_line_not_readable"
    ]


def test_remove_old_threads_keeps_a_thread_with_a_new_line(folder):
    now = SOME_TIME + timedelta(days=10)
    add_line(folder, "old", LineAuthor.NOTICE, "long ago", now=SOME_TIME)
    add_line(folder, "mixed", LineAuthor.NOTICE, "long ago", now=SOME_TIME)
    add_line(folder, "mixed", LineAuthor.NOTICE, "today", now=now - timedelta(hours=1))

    remove_old_threads(folder, older_than_days=7, now=now)

    assert [thread.title for thread in threads(folder)] == ["mixed"]


def test_remove_old_threads_without_a_folder_does_nothing(folder):
    remove_old_threads(folder)

    assert not folder.exists()


def test_thread_for_text_finds_the_longest_session_name():
    names = ["alpha", "alpha two"]

    assert thread_for_text("Alpha Two is done.", names, "general") == "session alpha two"
    assert thread_for_text("alpha asks you.", names, "general") == "session alpha"


def test_thread_for_text_uses_the_fallback_without_a_name():
    assert thread_for_text("The alphabet is done.", ["alpha"], "updates") == "updates"


def test_add_line_adds_threads_to_an_existing_gitignore_once(tmp_path, folder):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("sessions/\nboard/")

    add_line(folder, "mail", LineAuthor.NOTICE, "one")
    add_line(folder, "mail", LineAuthor.NOTICE, "two")
    (folder / "mail.jsonl").unlink()
    folder.rmdir()
    add_line(folder, "mail", LineAuthor.NOTICE, "three")

    assert gitignore.read_text() == "sessions/\nboard/\nthreads/\n"


def test_add_line_without_a_gitignore_creates_none(tmp_path, folder):
    add_line(folder, "mail", LineAuthor.NOTICE, "one")

    assert not (tmp_path / ".gitignore").exists()


def test_delete_thread_removes_the_thread_and_its_lines(folder):
    add_line(folder, "session alpha", LineAuthor.NOTICE, "done.", now=SOME_TIME)

    delete_thread(folder, "session alpha")

    assert threads(folder) == []
    assert lines_of(folder, "session alpha", 20) == []


def test_delete_thread_leaves_the_other_threads(folder):
    add_line(folder, "session alpha", LineAuthor.NOTICE, "done.", now=SOME_TIME)
    add_line(folder, "mail", LineAuthor.NOTICE, "Two new mails.", now=SOME_TIME)

    delete_thread(folder, "session alpha")

    assert [thread.title for thread in threads(folder)] == ["mail"]


def test_delete_thread_without_such_a_thread_does_nothing(folder):
    delete_thread(folder, "session alpha")
    add_line(folder, "mail", LineAuthor.NOTICE, "Two new mails.", now=SOME_TIME)

    delete_thread(folder, "session alpha")

    assert [thread.title for thread in threads(folder)] == ["mail"]


def test_a_line_after_the_delete_starts_the_thread_empty(folder):
    add_line(folder, "session alpha", LineAuthor.NOTICE, "old line", now=SOME_TIME)
    delete_thread(folder, "session alpha")

    add_line(folder, "session alpha", LineAuthor.NOTICE, "new line", now=SOME_TIME)

    assert lines_of(folder, "session alpha", 20) == [
        ThreadLine(SOME_TIME, LineAuthor.NOTICE, "new line")
    ]

import logging
from datetime import datetime, timedelta

import pytest

from jarvia.threads import (
    LineAuthor,
    ThreadLine,
    add_line,
    delete_thread,
    lines_of,
    move_lines,
    newest_talk,
    remove_old_threads,
    rename_thread,
    renamed_title,
    thread_for_text,
    threads,
)

SOME_TIME = datetime(2027, 1, 1, 10, 15, 0)


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "threads"


def test_newest_talk_holds_the_owner_and_jarvia_over_all_threads_in_order_of_time(folder):
    add_line(folder, "mail", LineAuthor.OWNER, "Read me the mail.", SOME_TIME)
    add_line(folder, "mail", LineAuthor.JARVIA, "Ada asks for the figures.", SOME_TIME)
    add_line(folder, "updates", LineAuthor.NOTICE, "The backup is done.", SOME_TIME)
    later = SOME_TIME + timedelta(minutes=5)
    add_line(folder, "printer access", LineAuthor.OWNER, "Can you reach the printer?", later)
    add_line(folder, "printer access", LineAuthor.JARVIA, "Yes.", later)

    talk = newest_talk(folder, 3)

    assert [(talk_line.title, talk_line.line.text) for talk_line in talk] == [
        ("mail", "Ada asks for the figures."),
        ("printer access", "Can you reach the printer?"),
        ("printer access", "Yes."),
    ]


def test_newest_talk_of_an_empty_folder_is_empty(folder):
    assert newest_talk(folder, 4) == []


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
    assert list(folder.glob("*.jsonl")) == [folder / "general.jsonl"]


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
    (folder / "threads.lock").unlink()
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


def line_at(minute, text, author=LineAuthor.OWNER):
    return ThreadLine(SOME_TIME + timedelta(minutes=minute), author, text)


def add(folder, title, line):
    add_line(folder, title, line.author, line.text, now=line.said_at)


def test_move_lines_puts_the_lines_in_the_target_in_time_order(folder):
    early, late, moved = line_at(1, "early"), line_at(5, "late"), line_at(3, "moved")
    add(folder, "session alpha-94", early)
    add(folder, "session alpha-94", late)
    add(folder, "general", moved)
    add(folder, "general", line_at(4, "stays"))

    moved_count = move_lines(folder, "general", [moved], "session alpha-94")

    assert moved_count == 1
    assert lines_of(folder, "session alpha-94", 20) == [early, moved, late]
    assert [line.text for line in lines_of(folder, "general", 20)] == ["stays"]


def test_move_lines_keeps_the_order_of_lines_of_the_same_second(folder):
    first, second = line_at(1, "first"), line_at(1, "second")
    add(folder, "session alpha", line_at(1, "already there"))
    add(folder, "general", first)
    add(folder, "general", second)

    move_lines(folder, "general", [first, second], "session alpha")

    texts = [line.text for line in lines_of(folder, "session alpha", 20)]
    assert texts == ["already there", "first", "second"]


def test_move_lines_leaves_a_line_that_is_no_longer_there(folder):
    add(folder, "general", line_at(1, "stays"))

    moved_count = move_lines(folder, "general", [line_at(2, "gone")], "session alpha")

    assert moved_count == 0
    assert [thread.title for thread in threads(folder)] == ["general"]


def test_move_lines_removes_a_source_without_lines(folder):
    only_line = line_at(1, "alpha is done.", LineAuthor.NOTICE)
    add(folder, "general", only_line)

    move_lines(folder, "general", [only_line], "session alpha-94")

    assert [thread.title for thread in threads(folder)] == ["session alpha-94"]
    assert lines_of(folder, "session alpha-94", 20) == [only_line]


def test_move_lines_keeps_a_broken_line_of_the_source(folder):
    add(folder, "general", line_at(1, "moved"))
    with (folder / "general.jsonl").open("a") as thread_file:
        thread_file.write("not json\n")

    move_lines(folder, "general", [line_at(1, "moved")], "holiday plan")

    assert (folder / "general.jsonl").read_text() == "not json\n"


def test_rename_thread_onto_an_existing_thread_merges_them_by_time(folder):
    add(folder, "holiday plan", line_at(1, "one"))
    add(folder, "holiday plan", line_at(3, "three"))
    add(folder, "june holiday", line_at(2, "two"))

    rename_thread(folder, "holiday plan", "june holiday")

    assert [thread.title for thread in threads(folder)] == ["june holiday"]
    texts = [line.text for line in lines_of(folder, "june holiday", 20)]
    assert texts == ["one", "two", "three"]


def test_renamed_title_follows_two_renames(folder):
    add(folder, "trip", line_at(1, "one"))
    rename_thread(folder, "trip", "holiday plan")
    rename_thread(folder, "holiday plan", "june holiday")

    assert renamed_title(folder, "trip") == "june holiday"
    assert renamed_title(folder, "holiday plan") == "june holiday"


def test_renamed_title_of_a_thread_never_renamed_is_none(folder):
    add(folder, "trip", line_at(1, "one"))

    assert renamed_title(folder, "trip") is None


def test_a_notice_with_the_stem_of_one_session_goes_to_its_thread():
    names = ["alpha-94", "beta_7"]

    assert thread_for_text("alpha is done.", names, "general") == "session alpha-94"
    assert thread_for_text("Beta asks you.", names, "general") == "session beta_7"


def test_a_stem_of_two_sessions_gives_the_fallback():
    names = ["alpha-94", "alpha-95"]

    assert thread_for_text("alpha is done.", names, "general") == "general"
    assert thread_for_text("alpha-95 is done.", names, "general") == "session alpha-95"


def test_a_name_without_a_digit_part_has_no_stem():
    names = ["my-project", "alpha"]

    assert thread_for_text("my is done.", names, "general") == "general"
    assert thread_for_text("alphabet is done.", names, "general") == "general"

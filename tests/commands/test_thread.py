from datetime import datetime

import pytest

from jarvia.cli import main
from jarvia.threads import LineAuthor, add_line, lines_of


@pytest.fixture
def threads_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    return tmp_path / "threads"


def test_thread_add_with_unknown_author_exits_1(threads_folder, capsys):
    assert main(["thread", "add", "mail", "robot", "Hello."]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1
    assert lines_of(threads_folder, "mail", 20) == []


def test_thread_add_then_show_prints_the_line(threads_folder, capsys):
    assert main(["thread", "add", "mail", "notice", "Two", "new", "mails", "from", "Ada."]) == 0
    assert capsys.readouterr().out == ""

    assert main(["thread", "show", "mail"]) == 0

    [shown_line] = capsys.readouterr().out.splitlines()
    assert shown_line.endswith(" notice: Two new mails from Ada.")


def test_thread_list_and_show_print_the_lines(threads_folder, capsys):
    add_line(threads_folder, "mail", LineAuthor.NOTICE, "old mail", datetime(2027, 1, 1, 9, 0))
    add_line(threads_folder, "mail", LineAuthor.JARVIA, "read it", datetime(2027, 1, 1, 9, 5))
    add_line(
        threads_folder, "session alpha", LineAuthor.OWNER, "push it", datetime(2027, 1, 1, 9, 30)
    )

    assert main(["thread", "list"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "session alpha  09:30  push it",
        "mail  09:05  read it",
    ]

    assert main(["thread", "show", "Mail", "--lines", "1"]) == 0
    assert capsys.readouterr().out.splitlines() == ["09:05 jarvia: read it"]


def test_thread_delete_removes_the_thread_and_prints_nothing(threads_folder, capsys):
    add_line(threads_folder, "session alpha", LineAuthor.NOTICE, "done.")
    add_line(threads_folder, "mail", LineAuthor.NOTICE, "Two new mails.")

    assert main(["thread", "delete", "session alpha"]) == 0
    assert main(["thread", "delete", "session nobody"]) == 0

    assert capsys.readouterr().out == ""
    assert lines_of(threads_folder, "session alpha", 20) == []
    assert lines_of(threads_folder, "mail", 20) != []

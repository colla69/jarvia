import json
import subprocess
from datetime import datetime, timedelta

import pytest

from jarvia.thread_tidying import (
    LineMove,
    ThreadRename,
    ThreadTidying,
    TidyPlan,
    apply_tidy_plan,
    ask_tidy_model,
    listed_titles,
    parse_tidy_plan,
    tidy_question,
)
from jarvia.threads import LineAuthor, add_line, lines_of, threads

SOME_TIME = datetime(2027, 1, 1, 10, 2, 0)
LONG_AFTER = SOME_TIME + timedelta(hours=1)


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "threads"


@pytest.fixture
def filed_threads(folder):
    """A notice about alpha-94 in general, a line of talk in updates, and a topic."""
    add_line(folder, "session alpha-94", LineAuthor.NOTICE, "alpha-94 started.", now=SOME_TIME)
    add_line(folder, "mail", LineAuthor.NOTICE, "Two new mails.", now=SOME_TIME)
    add_line(folder, "general", LineAuthor.NOTICE, "alpha is done.", now=SOME_TIME)
    add_line(
        folder,
        "updates",
        LineAuthor.OWNER,
        "open another one",
        now=SOME_TIME + timedelta(minutes=3),
    )
    add_line(
        folder,
        "holiday plan",
        LineAuthor.OWNER,
        "book the flight for the fifth",
        now=SOME_TIME + timedelta(minutes=5),
    )
    return folder


def plan_for(folder, answer):
    _, numbered_lines = tidy_question(folder)
    return parse_tidy_plan(json.dumps(answer), numbered_lines, listed_titles(folder))


def all_line_count(folder):
    return sum(thread.line_count for thread in threads(folder))


def test_the_question_numbers_the_lines_of_general_updates_and_topics(filed_threads):
    question, numbered_lines = tidy_question(filed_threads)

    assert question.split("Lines:\n")[1].splitlines() == [
        "1 | general | 10:02 notice: alpha is done.",
        "2 | updates | 10:05 you: open another one",
        "3 | holiday plan | 10:07 you: book the flight for the fifth",
    ]
    assert [numbered.title for numbered in numbered_lines] == [
        "general",
        "updates",
        "holiday plan",
    ]


def test_the_question_lists_mail_and_session_threads_without_lines(filed_threads):
    question, _ = tidy_question(filed_threads)

    threads_part, lines_part = question.split("Lines:\n")
    assert threads_part.splitlines()[0] == "Threads:"
    assert "- mail" in threads_part.splitlines()
    assert "- session alpha-94" in threads_part.splitlines()
    assert "Two new mails." not in lines_part
    assert "alpha-94 started." not in lines_part


def test_a_move_to_a_session_thread_is_accepted(filed_threads):
    plan = plan_for(filed_threads, {"moves": [{"lines": [1], "to": "Session Alpha-94"}]})

    [move] = plan.moves
    assert move.to_title == "session alpha-94"
    assert [numbered.line.text for numbered in move.lines] == ["alpha is done."]


def test_a_move_to_a_new_topic_title_is_accepted(filed_threads):
    plan = plan_for(filed_threads, {"moves": [{"lines": [2], "to": "new sessions"}]})

    assert [move.to_title for move in plan.moves] == ["new sessions"]


def test_a_move_with_an_unknown_number_is_dropped(filed_threads):
    plan = plan_for(filed_threads, {"moves": [{"lines": [1, 9], "to": "session alpha-94"}]})

    assert plan == TidyPlan()


@pytest.mark.parametrize("numbers", [[], ["1"], [True], "1"])
def test_a_move_without_line_numbers_is_dropped(filed_threads, numbers):
    plan = plan_for(filed_threads, {"moves": [{"lines": numbers, "to": "session alpha-94"}]})

    assert plan == TidyPlan()


def test_a_rename_of_a_session_thread_is_dropped(filed_threads):
    plan = plan_for(filed_threads, {"renames": [{"from": "session alpha-94", "to": "alpha"}]})

    assert plan == TidyPlan()


@pytest.mark.parametrize("fixed_title", ["mail", "updates", "general"])
def test_a_rename_of_mail_updates_or_general_is_dropped(filed_threads, fixed_title):
    plan = plan_for(filed_threads, {"renames": [{"from": fixed_title, "to": "june holiday"}]})

    assert plan == TidyPlan()


@pytest.mark.parametrize("target", ["mail", "general", "session alpha-94", "session beta"])
def test_a_rename_to_mail_general_or_a_session_is_dropped(filed_threads, target):
    plan = plan_for(filed_threads, {"renames": [{"from": "holiday plan", "to": target}]})

    assert plan == TidyPlan()


def test_a_rename_to_a_title_with_five_words_is_dropped(filed_threads):
    answer = {"renames": [{"from": "holiday plan", "to": "our big june holiday plan"}]}

    assert plan_for(filed_threads, answer) == TidyPlan()


def test_a_rename_of_a_topic_is_accepted(filed_threads):
    plan = plan_for(filed_threads, {"renames": [{"from": "holiday plan", "to": "june holiday"}]})

    assert plan.renames == (ThreadRename("holiday plan", "june holiday"),)


@pytest.mark.parametrize("answer", ["", "no change", "[]", '{"moves": "all"}'])
def test_an_answer_that_is_no_json_gives_an_empty_plan(filed_threads, answer):
    _, numbered_lines = tidy_question(filed_threads)

    assert parse_tidy_plan(answer, numbered_lines, listed_titles(filed_threads)) == TidyPlan()


def test_applying_a_plan_moves_and_renames_and_deletes_no_line(filed_threads):
    add_line(
        filed_threads, "june holiday", LineAuthor.OWNER, "a hotel", now=SOME_TIME + timedelta(1)
    )
    line_count_before = all_line_count(filed_threads)
    plan = plan_for(
        filed_threads,
        {
            "moves": [{"lines": [1], "to": "session alpha-94"}],
            "renames": [{"from": "holiday plan", "to": "june holiday"}],
        },
    )

    changed_count = apply_tidy_plan(filed_threads, plan)

    assert changed_count == 2
    assert all_line_count(filed_threads) == line_count_before
    assert [line.text for line in lines_of(filed_threads, "session alpha-94", 20)] == [
        "alpha-94 started.",
        "alpha is done.",
    ]
    assert lines_of(filed_threads, "general", 20) == []
    assert [line.text for line in lines_of(filed_threads, "june holiday", 20)] == [
        "book the flight for the fifth",
        "a hotel",
    ]
    assert [line.text for line in lines_of(filed_threads, "mail", 20)] == ["Two new mails."]


def test_a_plan_with_a_move_out_of_two_threads_moves_both_lines(filed_threads):
    _, numbered_lines = tidy_question(filed_threads)
    plan = TidyPlan(moves=(LineMove(tuple(numbered_lines[:2]), "session alpha-94"),))

    assert apply_tidy_plan(filed_threads, plan) == 2
    assert lines_of(filed_threads, "session alpha-94", 20)[-1].text == "open another one"


class FakeModel:
    def __init__(self, answer):
        self.answer = answer
        self.questions = []

    def __call__(self, question):
        self.questions.append(question)
        return self.answer


def test_a_pass_moves_a_line_to_the_session_it_names(filed_threads):
    model = FakeModel('{"moves": [{"lines": [1], "to": "session alpha-94"}], "renames": []}')
    tidying = ThreadTidying(filed_threads, model, 60, now=lambda: LONG_AFTER)

    assert tidying.tidy_once() == 1
    assert lines_of(filed_threads, "session alpha-94", 20)[-1].text == "alpha is done."


def test_a_pass_is_skipped_when_no_thread_changed(filed_threads):
    model = FakeModel('{"moves": [], "renames": []}')
    tidying = ThreadTidying(filed_threads, model, 60, now=lambda: LONG_AFTER)

    tidying.tidy_once()
    tidying.tidy_once()
    add_line(filed_threads, "general", LineAuthor.OWNER, "hello", now=SOME_TIME)
    tidying.tidy_once()

    assert len(model.questions) == 2


def test_a_line_filed_while_the_model_thinks_starts_the_next_pass(filed_threads):
    questions = []

    def model(question):
        questions.append(question)
        if len(questions) == 1:
            add_line(filed_threads, "general", LineAuthor.OWNER, "late line", now=SOME_TIME)
        return '{"moves": [], "renames": []}'

    tidying = ThreadTidying(filed_threads, model, 60, now=lambda: LONG_AFTER)
    tidying.tidy_once()
    tidying.tidy_once()

    assert len(questions) == 2
    assert "late line" in questions[1]


def test_a_pass_waits_while_the_newest_line_is_younger_than_a_minute(filed_threads):
    newest_time = SOME_TIME + timedelta(minutes=5)
    clock = [newest_time + timedelta(seconds=30)]
    model = FakeModel('{"moves": [], "renames": []}')
    tidying = ThreadTidying(filed_threads, model, 900, now=lambda: clock[0])

    tidying.tidy_once()
    assert model.questions == []

    clock[0] = newest_time + timedelta(seconds=61)
    tidying.tidy_once()
    assert len(model.questions) == 1


def test_a_model_without_an_answer_changes_nothing(filed_threads):
    files_before = {path.name: path.read_text() for path in filed_threads.glob("*.jsonl")}
    tidying = ThreadTidying(filed_threads, FakeModel(None), 60, now=lambda: LONG_AFTER)

    assert tidying.tidy_once() == 0
    assert {path.name: path.read_text() for path in filed_threads.glob("*.jsonl")} == files_before


def test_a_pass_without_threads_asks_nothing(folder):
    model = FakeModel('{"moves": [], "renames": []}')

    assert ThreadTidying(folder, model, 60, now=lambda: LONG_AFTER).tidy_once() == 0
    assert model.questions == []


class FakeRun:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def __call__(self, command_line, **options):
        self.calls.append((command_line, options))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def test_ask_tidy_model_starts_claude_without_tools_and_returns_none_on_a_timeout():
    timing_out = FakeRun(subprocess.TimeoutExpired("claude", 120))

    assert ask_tidy_model("claude", "sonnet", 120, "Threads:", run=timing_out) is None

    [(command_line, options)] = timing_out.calls
    assert command_line[:4] == ["claude", "-p", "--model", "sonnet"]
    assert command_line[command_line.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in command_line
    assert "--no-session-persistence" in command_line
    assert options["input"] == "Threads:"
    assert options["timeout"] == 120


def test_ask_tidy_model_gives_the_answer_or_none_on_a_failure():
    answered = FakeRun(subprocess.CompletedProcess([], 0, stdout='{"moves": []}'))
    failed = FakeRun(subprocess.CompletedProcess([], 1, stdout="error"))
    missing = FakeRun(FileNotFoundError("claude"))

    assert ask_tidy_model("claude", "sonnet", 120, "q", run=answered) == '{"moves": []}'
    assert ask_tidy_model("claude", "sonnet", 120, "q", run=failed) is None
    assert ask_tidy_model("claude", "sonnet", 120, "q", run=missing) is None

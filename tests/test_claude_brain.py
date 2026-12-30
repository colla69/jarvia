import json
import sys
import time
from pathlib import Path

import pytest

from jarvia import claude_brain
from jarvia.claude_brain import SPOKEN_STYLE, BrainUnavailable, ClaudeBrain

FAKE_CLAUDE_SCRIPT = Path(__file__).parent / "fixtures" / "fake_claude.py"


@pytest.fixture(scope="session")
def fake_claude(tmp_path_factory):
    """A command that runs the fake with the Python of this test run, on any system."""
    command = tmp_path_factory.mktemp("bin") / "claude"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLAUDE_SCRIPT}" "$@"\n')
    command.chmod(0o755)
    return str(command)


@pytest.fixture
def report_path(tmp_path, monkeypatch):
    path = tmp_path / "report.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_REPORT", str(path))
    return path


@pytest.fixture
def brain(tmp_path, report_path, fake_claude):
    with ClaudeBrain(tmp_path, command=fake_claude) as brain:
        yield brain


def read_starts(report_path):
    return [entry for entry in read_report(report_path) if "arguments" in entry]


def read_user_messages(report_path):
    return [entry["user_message"] for entry in read_report(report_path) if "user_message" in entry]


def read_report(report_path):
    return [json.loads(line) for line in report_path.read_text().splitlines()]


def test_starts_claude_in_the_folder_with_its_arguments(tmp_path, report_path, fake_claude):
    folder = tmp_path / "helper"
    folder.mkdir()

    with ClaudeBrain(folder, fake_claude, ["--model", "made-up-model"]) as brain:
        list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert start["folder"] == str(folder.resolve())
    assert start["arguments"] == [
        "-p",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "--include-partial-messages",
        "--append-system-prompt",
        SPOKEN_STYLE,
        "--model",
        "made-up-model",
    ]


def test_starts_nothing_before_the_first_question(brain, report_path):
    assert not report_path.exists()


def test_hides_api_credentials_from_claude(brain, report_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "made-up-token")
    monkeypatch.setenv("SOME_OTHER_SETTING", "kept")

    list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert "ANTHROPIC_API_KEY" not in start["environment"]
    assert "ANTHROPIC_AUTH_TOKEN" not in start["environment"]
    assert start["environment"]["SOME_OTHER_SETTING"] == "kept"


def test_sends_the_question_as_a_user_message(brain, report_path):
    list(brain.ask("Wie geht's?\nUnd dir, Zoë?"))

    [user_message] = read_user_messages(report_path)
    assert user_message["type"] == "user"
    assert user_message["priority"] == "later"
    assert user_message["message"] == {"role": "user", "content": "Wie geht's?\nUnd dir, Zoë?"}


def test_yields_the_first_piece_before_the_turn_ends(brain, tmp_path, monkeypatch):
    gate = tmp_path / "gate"
    monkeypatch.setenv("FAKE_CLAUDE_GATE", str(gate))

    answer = brain.ask("Is it done?")

    assert next(answer) == "It is "
    gate.touch()
    assert list(answer) == ["done."]


def test_uses_one_child_for_two_questions(brain, report_path):
    assert list(brain.ask("One?")) == ["It is ", "done."]
    assert list(brain.ask("Two?")) == ["It is ", "done."]

    assert len(read_starts(report_path)) == 1
    questions = [message["message"]["content"] for message in read_user_messages(report_path)]
    assert questions == ["One?", "Two?"]


def test_yields_no_thinking_no_tools_and_no_subagent_text(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_with_tool_use")

    # The line breaks keep the text before and after the tool call from running together.
    assert list(brain.ask("What is here?")) == ["Let me look.", "\n", "One file.", "\n"]


def test_leaves_out_a_turn_that_no_question_started(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_after_a_background_turn")

    assert list(brain.ask("Is it done?")) == ["It is ", "done."]


def test_the_rest_of_an_abandoned_answer_does_not_reach_the_next_one(brain):
    abandoned_answer = brain.ask("One?")
    next(abandoned_answer)
    abandoned_answer.close()

    assert list(brain.ask("Two?")) == ["It is ", "done."]


def test_a_child_that_dies_during_a_turn_is_reported_and_replaced(brain, report_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "exit_in_the_middle")
    answer = brain.ask("Is it done?")
    assert next(answer) == "It is "
    with pytest.raises(BrainUnavailable, match="first made-up problem\nlast made-up problem"):
        next(answer)

    monkeypatch.delenv("FAKE_CLAUDE_SCENARIO")
    assert list(brain.ask("And now?")) == ["It is ", "done."]
    assert len(read_starts(report_path)) == 2


def test_a_child_that_died_between_questions_is_reported_and_replaced(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "exit_after_the_answer")
    list(brain.ask("One?"))
    with pytest.raises(BrainUnavailable, match="made-up problem while idle"):
        list(brain.ask("Two?"))

    monkeypatch.delenv("FAKE_CLAUDE_SCENARIO")
    assert list(brain.ask("Three?")) == ["It is ", "done."]


@pytest.mark.parametrize(
    ("scenario", "error_text"),
    [
        ("fail_with_a_result_text", "Made-up sign-in problem"),
        ("fail_with_an_error_list", "Made-up failure one\nMade-up failure two"),
        ("fail_without_naming_the_question", "Made-up failure one\nMade-up failure two"),
        ("write_a_broken_line", "not JSON"),
    ],
)
def test_an_error_from_claude_is_raised(brain, monkeypatch, scenario, error_text):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", scenario)

    with pytest.raises(BrainUnavailable, match=error_text):
        list(brain.ask("Hi"))


def test_a_missing_command_is_reported(tmp_path):
    brain = ClaudeBrain(tmp_path, command=str(tmp_path / "no-such-command"))

    with pytest.raises(BrainUnavailable, match="no-such-command"):
        list(brain.ask("Hi"))


def test_close_ends_the_child_by_closing_its_stdin(brain):
    list(brain.ask("Hi"))
    child = brain._child

    brain.close()

    assert child.returncode == 0


def test_close_terminates_a_child_that_does_not_end_by_itself(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_IGNORES_CLOSED_STDIN", "1")
    monkeypatch.setattr(claude_brain, "CLOSE_TIMEOUT_SECONDS", 0.2)
    list(brain.ask("Hi"))
    child = brain._child
    started_at = time.monotonic()

    brain.close()

    assert child.returncode != 0
    assert time.monotonic() - started_at < 5


def test_the_context_manager_closes_the_child(tmp_path, fake_claude):
    with ClaudeBrain(tmp_path, command=fake_claude) as brain:
        list(brain.ask("Hi"))
        child = brain._child

    assert child.returncode == 0


def test_close_without_a_child_does_nothing(tmp_path, fake_claude):
    ClaudeBrain(tmp_path, command=fake_claude).close()

import json
import os
import sys
import time
from pathlib import Path

import pytest

from jarvia import claude_brain
from jarvia.character import character_prompt
from jarvia.claude_brain import BrainChoice, BrainUnavailable, ClaudeBrain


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
        character_prompt(),
        "--model",
        "made-up-model",
    ]


def test_a_given_system_prompt_replaces_the_default_one(tmp_path, report_path, fake_claude):
    with ClaudeBrain(tmp_path, fake_claude, system_prompt="Made-up prompt") as brain:
        list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert start["arguments"][-2:] == ["--append-system-prompt", "Made-up prompt"]
    assert character_prompt() not in start["arguments"]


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


def test_keeps_jarvias_own_sound_devices_from_claude(brain, report_path, monkeypatch):
    monkeypatch.setenv("PULSE_SOURCE", "alsa_input.made-up-mic")
    monkeypatch.setenv("PULSE_SINK", "alsa_output.made-up-headset")

    list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert "PULSE_SOURCE" not in start["environment"]
    assert "PULSE_SINK" not in start["environment"]


def test_the_child_finds_the_commands_of_this_installation_first(brain, report_path, monkeypatch):
    monkeypatch.setenv("PATH", os.pathsep.join(["/made-up/bin", "/bin"]))

    list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    own_folder = str(Path(sys.executable).parent)
    assert start["environment"]["PATH"].split(os.pathsep) == [own_folder, "/made-up/bin", "/bin"]


def test_an_empty_path_does_not_make_the_child_search_its_working_folder(
    brain, report_path, monkeypatch
):
    monkeypatch.setenv("PATH", "")

    list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert start["environment"]["PATH"] == str(Path(sys.executable).parent)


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


def test_a_background_turn_while_a_question_waits_becomes_a_notice(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_after_a_background_turn")

    assert list(brain.ask("Is it done?")) == ["It is ", "done."]

    assert brain.next_notice(5) == "A background job ended."
    assert brain.next_notice(0.01) is None


def test_a_background_turn_becomes_one_notice_per_sentence(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_before_a_background_turn")
    list(brain.ask("Is it done?"))

    notices = [brain.next_notice(5) for _ in range(3)]

    assert notices == ["The build is done.", "Two tests fail.", "Shall I look?"]
    assert brain.next_notice(0.01) is None


def test_a_background_turn_between_two_questions_reaches_neither_answer(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_before_a_background_turn")

    assert list(brain.ask("One?")) == ["It is ", "done."]
    assert list(brain.ask("Two?")) == ["It is ", "done."]


def test_a_background_turn_without_text_gives_no_notice(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_before_a_silent_background_turn")
    list(brain.ask("One?"))
    # The second answer comes after the silent turn, so that turn has been read by then.
    list(brain.ask("Two?"))

    assert brain.next_notice(0.01) is None


def test_a_background_turn_marked_not_for_speech_gives_no_notice(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "answer_before_a_background_turn_not_for_speech")
    list(brain.ask("One?"))
    # The second answer comes after the marked turn, so that turn has been read by then.
    list(brain.ask("Two?"))

    assert brain.next_notice(0.01) is None


def test_there_is_no_notice_before_the_first_question(brain, report_path):
    assert brain.next_notice(0.01) is None
    assert not report_path.exists()


def test_the_rest_of_an_abandoned_answer_is_no_notice(brain):
    abandoned_answer = brain.ask("One?")
    next(abandoned_answer)
    abandoned_answer.close()
    list(brain.ask("Two?"))

    assert brain.next_notice(0.01) is None


def test_a_broken_line_between_questions_does_not_fail_the_next_one(brain, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "write_a_broken_line_between_questions")
    list(brain.ask("One?"))
    assert brain.next_notice(5) == "Still here."

    assert list(brain.ask("Two?")) == ["It is ", "done."]


def test_close_ends_the_reader_thread(brain):
    list(brain.ask("Hi"))

    brain.close()

    assert brain._output.has_ended()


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


def test_a_child_that_died_between_questions_is_replaced(brain, report_path, monkeypatch, caplog):
    monkeypatch.setenv("FAKE_CLAUDE_SCENARIO", "exit_after_the_answer")
    list(brain.ask("One?"))
    brain._output.wait_for_end(5)
    monkeypatch.delenv("FAKE_CLAUDE_SCENARIO")

    assert brain.next_notice(0.01) is None
    assert list(brain.ask("Two?")) == ["It is ", "done."]

    assert len(read_starts(report_path)) == 2
    assert "made-up problem while idle" in caplog.text


@pytest.mark.parametrize(
    ("scenario", "error_text"),
    [
        ("fail_with_a_result_text", "Made-up sign-in problem"),
        ("fail_with_an_error_list", "Made-up failure one\nMade-up failure two"),
        ("fail_without_naming_the_question", "Made-up failure one\nMade-up failure two"),
        ("write_a_broken_line", "not JSON"),
        ("write_an_unknown_shape", "unknown shape"),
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


SAVED_SESSION_ID = "11111111-1111-4111-8111-111111111111"
NEW_SESSION_ID = "00000000-0000-4000-8000-000000000001"


def test_saves_the_session_id_after_an_answer(tmp_path, report_path, fake_claude):
    session_file = tmp_path / "state" / "helper-session"

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        list(brain.ask("Hi"))

    assert session_file.read_text() == NEW_SESSION_ID


def test_a_new_brain_resumes_the_saved_session(tmp_path, report_path, fake_claude):
    session_file = tmp_path / "helper-session"
    session_file.write_text(SAVED_SESSION_ID + "\n")

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        assert list(brain.ask("Hi")) == ["It is ", "done."]

    [start] = read_starts(report_path)
    assert start["arguments"][-2:] == ["--resume", SAVED_SESSION_ID]
    assert session_file.read_text() == SAVED_SESSION_ID


def test_starts_a_new_session_without_a_session_file(brain, report_path):
    list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert "--resume" not in start["arguments"]


def test_ignores_a_session_file_that_holds_no_uuid(tmp_path, report_path, fake_claude):
    session_file = tmp_path / "helper-session"
    session_file.write_text("--dangerously-skip-permissions")

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        assert list(brain.ask("Hi")) == ["It is ", "done."]

    [start] = read_starts(report_path)
    assert "--resume" not in start["arguments"]


def test_asks_again_in_a_new_session_when_the_saved_one_is_gone(
    tmp_path, report_path, fake_claude, monkeypatch, caplog
):
    monkeypatch.setenv("FAKE_CLAUDE_EXITS_AT_START", "when_resumed")
    session_file = tmp_path / "helper-session"
    session_file.write_text(SAVED_SESSION_ID)

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        assert list(brain.ask("Hi")) == ["It is ", "done."]

    first_start, second_start = read_starts(report_path)
    assert first_start["arguments"][-2:] == ["--resume", SAVED_SESSION_ID]
    assert "--resume" not in second_start["arguments"]
    assert [message["message"]["content"] for message in read_user_messages(report_path)] == ["Hi"]
    assert "helper_session_not_resumed" in caplog.text
    assert session_file.read_text() == NEW_SESSION_ID


def test_a_second_failure_is_reported(tmp_path, report_path, fake_claude, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_EXITS_AT_START", "always")
    session_file = tmp_path / "helper-session"
    session_file.write_text(SAVED_SESSION_ID)

    with (
        ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain,
        pytest.raises(BrainUnavailable, match="has exited"),
    ):
        list(brain.ask("Hi"))

    assert len(read_starts(report_path)) == 2


def test_an_answer_survives_a_session_file_that_cannot_be_written(
    tmp_path, report_path, fake_claude, caplog
):
    blocking_file = tmp_path / "not-a-folder"
    blocking_file.write_text("")
    session_file = blocking_file / "helper-session"

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        assert list(brain.ask("Hi")) == ["It is ", "done."]

    assert "helper_session_not_saved" in caplog.text


def test_the_command_line_holds_the_chosen_model_and_effort_after_the_extra_arguments(
    tmp_path, report_path, fake_claude
):
    choice = BrainChoice("sonnet", "low")

    with ClaudeBrain(tmp_path, fake_claude, ["--model", "old-model"], choice=choice) as brain:
        list(brain.ask("Hi"))

    [start] = read_starts(report_path)
    assert start["arguments"][-6:] == [
        "--model",
        "old-model",
        "--model",
        "sonnet",
        "--effort",
        "low",
    ]


@pytest.mark.parametrize(
    ("choice", "arguments"),
    [
        (BrainChoice(), []),
        (BrainChoice(model="opus"), ["--model", "opus"]),
        (BrainChoice(effort="max"), ["--effort", "max"]),
    ],
)
def test_an_empty_model_or_effort_gives_no_argument(choice, arguments):
    assert choice.arguments() == arguments


def test_a_change_between_two_questions_resumes_the_same_session_in_a_new_child(
    tmp_path, report_path, fake_claude
):
    session_file = tmp_path / "helper-session"

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        list(brain.ask("One?"))
        brain.use_model("sonnet", "high")
        assert list(brain.ask("Two?")) == ["It is ", "done."]
        list(brain.ask("Three?"))

    first_start, second_start = read_starts(report_path)
    assert "--model" not in first_start["arguments"]
    assert second_start["arguments"][-6:] == [
        "--model",
        "sonnet",
        "--effort",
        "high",
        "--resume",
        NEW_SESSION_ID,
    ]
    assert session_file.read_text() == NEW_SESSION_ID


def test_a_change_keeps_the_session_also_without_a_session_file(brain, report_path):
    list(brain.ask("One?"))
    brain.use_model("haiku", "")
    list(brain.ask("Two?"))

    _, second_start = read_starts(report_path)
    assert second_start["arguments"][-4:] == ["--model", "haiku", "--resume", NEW_SESSION_ID]


def test_the_same_choice_again_starts_no_new_child(brain, report_path):
    list(brain.ask("One?"))
    brain.use_model("", "")
    list(brain.ask("Two?"))

    assert len(read_starts(report_path)) == 1


def test_a_change_during_an_answer_waits_for_the_end_of_the_answer(
    brain, report_path, tmp_path, monkeypatch
):
    gate = tmp_path / "gate"
    monkeypatch.setenv("FAKE_CLAUDE_GATE", str(gate))
    answer = brain.ask("Is it done?")
    assert next(answer) == "It is "

    brain.use_model("sonnet", "")
    gate.touch()

    assert list(answer) == ["done."]
    assert len(read_starts(report_path)) == 1
    list(brain.ask("And now?"))
    _, second_start = read_starts(report_path)
    assert "sonnet" in second_start["arguments"]


def test_an_unknown_model_goes_back_to_the_last_choice_and_keeps_the_session(
    tmp_path, report_path, fake_claude, monkeypatch
):
    monkeypatch.setenv("FAKE_CLAUDE_UNKNOWN_MODEL", "made-up-model")
    session_file = tmp_path / "helper-session"
    choice = BrainChoice("sonnet", "")

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file, choice=choice) as brain:
        list(brain.ask("One?"))
        brain.use_model("made-up-model", "")
        answer = list(brain.ask("Two?"))
        brain.use_model("made-up-model", "")
        list(brain.ask("Three?"))

    assert answer == [
        "I could not switch to made-up-model, so I stay with sonnet.\n",
        "It is ",
        "done.",
    ]
    assert session_file.read_text() == NEW_SESSION_ID
    first_start, failed_start, kept_start = read_starts(report_path)
    assert failed_start["arguments"][-4:] == [
        "--model",
        "made-up-model",
        "--resume",
        NEW_SESSION_ID,
    ]
    assert kept_start["arguments"][-4:] == ["--model", "sonnet", "--resume", NEW_SESSION_ID]


def test_a_model_refused_with_an_error_result_goes_back_to_the_last_choice(
    tmp_path, report_path, fake_claude, monkeypatch
):
    monkeypatch.setenv("FAKE_CLAUDE_REFUSED_MODEL", "made-up-model")
    session_file = tmp_path / "helper-session"

    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        list(brain.ask("One?"))
        brain.use_model("made-up-model", "")
        answer = list(brain.ask("Two?"))

    assert answer[0] == "I could not switch to made-up-model, so I stay with the default model.\n"
    assert answer[1:] == ["It is ", "done."]
    assert session_file.read_text() == NEW_SESSION_ID
    kept_start = read_starts(report_path)[-1]
    assert "--model" not in kept_start["arguments"]
    assert kept_start["arguments"][-2:] == ["--resume", NEW_SESSION_ID]


def test_an_unknown_model_at_the_first_start_goes_back_to_the_default_and_keeps_the_session(
    tmp_path, report_path, fake_claude, monkeypatch
):
    monkeypatch.setenv("FAKE_CLAUDE_UNKNOWN_MODEL", "made-up-model")
    session_file = tmp_path / "helper-session"
    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file) as brain:
        list(brain.ask("One?"))
    saved_session = session_file.read_text()

    bad_choice = BrainChoice("made-up-model", "")
    with ClaudeBrain(tmp_path, fake_claude, session_file=session_file, choice=bad_choice) as brain:
        answer = list(brain.ask("Two?"))

    assert answer[0] == "I could not switch to made-up-model, so I stay with the default model.\n"
    assert session_file.read_text() == saved_session
    kept_start = read_starts(report_path)[-1]
    assert "--model" not in kept_start["arguments"]
    assert kept_start["arguments"][-2:] == ["--resume", saved_session]


def test_the_brain_reports_the_model_that_claude_names(brain):
    names = []
    brain.follow_model_name(names.append)

    list(brain.ask("One?"))
    brain.use_model("opus", "")
    list(brain.ask("Two?"))

    assert names == ["made-up-default-model", "opus"]
    assert brain.answering_model == "opus"

"""Stands in for the `claude` command in tests. It reads and writes the same JSON lines.

The message shapes come from https://code.claude.com/docs/en/agent-sdk/typescript.
Environment variables steer it:

- FAKE_CLAUDE_SCENARIO: what one turn does. The keys of SCENARIOS are the choices, and
  "answer" is the default.
- FAKE_CLAUDE_GATE: a file. The fake finishes its answer only when that file exists.
- FAKE_CLAUDE_REPORT: a file. Each start adds one JSON line with the arguments, the working
  directory and the environment. Each user message adds one JSON line too.
- FAKE_CLAUDE_IGNORES_CLOSED_STDIN: when set, the fake keeps running after its stdin closes.
- FAKE_CLAUDE_EXITS_AT_START: "when_resumed" makes a start with `--resume` fail as if the
  session were gone. "always" makes every start fail.
- FAKE_CLAUDE_UNKNOWN_MODEL: a model name. A start with `--model` and this name fails.
- FAKE_CLAUDE_REFUSED_MODEL: a model name. A start with `--model` and this name runs, but
  answers each question with an error result.

The `init` message names the model after `--model`, or DEFAULT_MODEL.

Each result names the session: the one after `--resume`, or NEW_SESSION_ID.
"""

import json
import os
import sys
import time
from pathlib import Path

GATE_TIMEOUT_SECONDS = 5
NEW_SESSION_ID = "00000000-0000-4000-8000-000000000001"
# The model that the fake names in its `init` message without `--model`.
DEFAULT_MODEL = "made-up-default-model"
# The session that this run of the fake names in its results.
session_id = NEW_SESSION_ID


def main() -> None:
    report({"arguments": sys.argv[1:], "folder": os.getcwd(), "environment": dict(os.environ)})
    resumed_session_id = argument_after("--resume")
    exits_at_start = os.environ.get("FAKE_CLAUDE_EXITS_AT_START")
    if exits_at_start == "always" or (exits_at_start == "when_resumed" and resumed_session_id):
        print(f"No conversation found with session ID: {resumed_session_id}", file=sys.stderr)
        raise SystemExit(1)
    model = argument_after("--model")
    if model is not None and model == os.environ.get("FAKE_CLAUDE_UNKNOWN_MODEL"):
        print(f"There's an issue with the selected model ({model}).", file=sys.stderr)
        raise SystemExit(1)
    global session_id
    session_id = resumed_session_id or NEW_SESSION_ID
    write(
        {
            "type": "system",
            "subtype": "init",
            "session_id": session_id,
            "model": model or DEFAULT_MODEL,
        }
    )
    for line in sys.stdin:
        user_message = json.loads(line)
        report({"user_message": user_message})
        run_turn = SCENARIOS[os.environ.get("FAKE_CLAUDE_SCENARIO", "answer")]
        if model is not None and model == os.environ.get("FAKE_CLAUDE_REFUSED_MODEL"):
            run_turn = refuse_the_model
        run_turn(user_message)
    if "FAKE_CLAUDE_IGNORES_CLOSED_STDIN" in os.environ:
        time.sleep(60)


def answer(user_message: dict) -> None:
    echo = echo_of(user_message)
    start_turn(echo)
    write_text("It is ")
    wait_for_gate()
    write_text("done.")
    write_result(echo)


def answer_with_tool_use(user_message: dict) -> None:
    echo = echo_of(user_message)
    start_turn(echo)
    write_delta({"type": "thinking_delta", "thinking": "A secret thought."})
    write_event({"type": "content_block_stop", "index": 0})
    write_text("Let me look.")
    write_event({"type": "content_block_stop", "index": 1})
    write_delta({"type": "input_json_delta", "partial_json": '{"command": "ls"}'})
    write_event({"type": "content_block_stop", "index": 2})
    tool_use = {"type": "tool_use", "id": "tool-1", "name": "Bash", "input": {"command": "ls"}}
    write({"type": "assistant", "message": {"content": [tool_use]}, "parent_tool_use_id": None})
    tool_result = {"type": "tool_result", "tool_use_id": "tool-1", "content": "notes.txt"}
    write({"type": "user", "message": {"content": [tool_result]}, "parent_tool_use_id": None})
    subagent_text = {"type": "text", "text": "I am a subagent."}
    write(
        {
            "type": "assistant",
            "message": {"content": [subagent_text]},
            "parent_tool_use_id": "tool-1",
        }
    )
    write_text("One file.")
    write_event({"type": "content_block_stop", "index": 0})
    whole_text = {"type": "text", "text": "One file."}
    write({"type": "assistant", "message": {"content": [whole_text]}, "parent_tool_use_id": None})
    write_result(echo)


def answer_after_a_background_turn(user_message: dict) -> None:
    start_turn({})
    write_text("A background job ended.")
    write_result({"origin": {"kind": "task-notification"}})
    answer(user_message)


def answer_before_a_background_turn(user_message: dict) -> None:
    answer(user_message)
    start_turn({})
    write_text("The build is done. Two te")
    write_text("sts fail.")
    write_event({"type": "content_block_stop", "index": 0})
    write_text("Shall I look?")
    write_result({"origin": {"kind": "task-notification"}})


def answer_before_a_silent_background_turn(user_message: dict) -> None:
    answer(user_message)
    start_turn({})
    write_result({"origin": {"kind": "task-notification"}})


def answer_before_a_background_turn_not_for_speech(user_message: dict) -> None:
    answer(user_message)
    start_turn({})
    write_text("I sent the answer to the other session.\n[not for speech]\n")
    write_result({"origin": {"kind": "task-notification"}})


def write_a_broken_line_between_questions(user_message: dict) -> None:
    answer(user_message)
    print("this is not JSON", flush=True)
    # A test waits for this turn, and then knows that the broken line has arrived too.
    start_turn({})
    write_text("Still here.")
    write_result({"origin": {"kind": "task-notification"}})


def exit_in_the_middle(user_message: dict) -> None:
    start_turn(echo_of(user_message))
    write_text("It is ")
    print("first made-up problem", file=sys.stderr)
    print("last made-up problem", file=sys.stderr)
    raise SystemExit(1)


def exit_after_the_answer(user_message: dict) -> None:
    answer(user_message)
    print("made-up problem while idle", file=sys.stderr)
    raise SystemExit(1)


def fail_with_a_result_text(user_message: dict) -> None:
    write_result(
        {**echo_of(user_message), "is_error": True, "result": "Made-up sign-in problem"},
    )


def refuse_the_model(user_message: dict) -> None:
    write_result(
        {
            **echo_of(user_message),
            "is_error": True,
            "result": "There's an issue with the selected model.",
        },
    )


def fail_with_an_error_list(user_message: dict) -> None:
    write_failed_run(echo_of(user_message))


def fail_without_naming_the_question(user_message: dict) -> None:
    write_failed_run({})


def write_a_broken_line(user_message: dict) -> None:
    print("this is not JSON", flush=True)


def write_an_unknown_shape(user_message: dict) -> None:
    print("[]", flush=True)


SCENARIOS = {
    "answer_before_a_background_turn": answer_before_a_background_turn,
    "answer_before_a_silent_background_turn": answer_before_a_silent_background_turn,
    "answer_before_a_background_turn_not_for_speech": (
        answer_before_a_background_turn_not_for_speech
    ),
    "write_a_broken_line_between_questions": write_a_broken_line_between_questions,
    "write_an_unknown_shape": write_an_unknown_shape,
    "answer": answer,
    "answer_with_tool_use": answer_with_tool_use,
    "answer_after_a_background_turn": answer_after_a_background_turn,
    "exit_in_the_middle": exit_in_the_middle,
    "exit_after_the_answer": exit_after_the_answer,
    "fail_with_a_result_text": fail_with_a_result_text,
    "fail_with_an_error_list": fail_with_an_error_list,
    "fail_without_naming_the_question": fail_without_naming_the_question,
    "write_a_broken_line": write_a_broken_line,
}


def echo_of(user_message: dict) -> dict:
    message_id = user_message["uuid"]
    return {"user_message_uuid": message_id, "user_message_uuids": [message_id]}


def start_turn(echo: dict) -> None:
    write_event({"type": "message_start", "message": {"role": "assistant"}}, echo)


def write_text(text: str) -> None:
    write_delta({"type": "text_delta", "text": text})


def write_delta(delta: dict) -> None:
    write_event({"type": "content_block_delta", "index": 0, "delta": delta})


def write_event(event: dict, extra_fields: dict | None = None) -> None:
    write(
        {
            "type": "stream_event",
            "event": event,
            "parent_tool_use_id": None,
            **(extra_fields or {}),
        }
    )


def write_result(extra_fields: dict) -> None:
    write(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "The whole answer.",
            "session_id": session_id,
            **extra_fields,
        }
    )


def write_failed_run(extra_fields: dict) -> None:
    write(
        {
            "type": "result",
            "subtype": "error_during_execution",
            "is_error": True,
            "errors": ["Made-up failure one", "Made-up failure two"],
            **extra_fields,
        }
    )


def argument_after(flag: str) -> str | None:
    arguments = sys.argv[1:]
    if flag not in arguments:
        return None
    return arguments[arguments.index(flag) + 1]


def write(message: dict) -> None:
    print(json.dumps(message), flush=True)


def wait_for_gate() -> None:
    gate = os.environ.get("FAKE_CLAUDE_GATE")
    if gate is None:
        return
    deadline = time.monotonic() + GATE_TIMEOUT_SECONDS
    while not Path(gate).exists():
        if time.monotonic() > deadline:
            raise SystemExit("the gate never opened")
        time.sleep(0.01)


def report(entry: dict) -> None:
    report_path = os.environ.get("FAKE_CLAUDE_REPORT")
    if report_path is not None:
        with open(report_path, "a", encoding="utf-8") as report_file:
            report_file.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    main()

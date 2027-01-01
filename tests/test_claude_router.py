import json
import queue
from datetime import datetime

import pytest

from jarvia.claude_router import ClaudeRouter, RouterUnavailable
from jarvia.router import Route
from jarvia.threads import LineAuthor, Thread, ThreadLine

SESSION_NAMES = ["alpha", "beta"]
# Short, so a test that waits for the timeout stays fast.
SHORT_TIMEOUT_SECONDS = 0.05


class FakeOutput:
    """The output of the fake process: the lines that the test or the fake puts in, then the end."""

    def __init__(self) -> None:
        self._lines: queue.Queue[str | None] = queue.Queue()

    def put(self, line: str | None) -> None:
        self._lines.put(line)

    def __enter__(self):
        return self

    def __exit__(self, *exception_info):
        return None

    def __iter__(self):
        while (line := self._lines.get()) is not None:
            yield line


class FakeInput:
    def __init__(self, on_message) -> None:
        self._on_message = on_message
        self.is_closed = False

    def write(self, text: str) -> None:
        self._on_message(json.loads(text))

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.is_closed = True


class FakeProcess:
    """Answers each message with the next of `answers`.

    A text is the result of a turn that went well, a dict the whole result message, and None
    gives no answer at all.
    """

    def __init__(self, command_line: list[str], answers: list[str | dict | None]) -> None:
        self.command_line = command_line
        self.messages: list[dict] = []
        self.stdout = FakeOutput()
        self.stdin = FakeInput(self._take_message)
        self.is_terminated = False
        self._answers = answers

    def _take_message(self, message: dict) -> None:
        self.messages.append(message)
        answer = self._answers.pop(0)
        if answer is None:
            return
        self.stdout.put(json.dumps({"type": "assistant", "message": {}}) + "\n")
        if isinstance(answer, str):
            answer = {"type": "result", "is_error": False, "result": answer}
        self.stdout.put(json.dumps(answer) + "\n")

    def terminate(self) -> None:
        self.is_terminated = True
        self.stdout.put(None)

    def wait(self, timeout=None) -> int:
        return 0


class FakeStarter:
    """Starts a new fake process each time; all of them share the list of answers."""

    def __init__(self, answers: list[str | None]) -> None:
        self._answers = answers
        self.processes: list[FakeProcess] = []
        # With True, each further start fails as when `claude` is missing.
        self.fails = False

    def __call__(self, command_line: list[str]) -> FakeProcess:
        if self.fails:
            raise FileNotFoundError("no such command: claude")
        process = FakeProcess(command_line, self._answers)
        self.processes.append(process)
        return process


def router_with(answers: list[str | None]) -> tuple[ClaudeRouter, FakeStarter]:
    starter = FakeStarter(answers)
    router = ClaudeRouter("claude", "haiku", SHORT_TIMEOUT_SECONDS, start_process=starter)
    router.start()
    return router, starter


def test_the_answer_of_the_model_becomes_the_route():
    router, starter = router_with(['{"route": "connect", "argument": "beta"}'])

    route = router.route("now connect me to beta", "alpha", SESSION_NAMES)

    assert route == Route("connect", "beta")
    content = starter.processes[0].messages[0]["message"]["content"]
    assert content == (
        "ROUTE\nConnected session: alpha\nSessions: alpha, beta\nLine: now connect me to beta"
    )


def test_the_router_answers_a_thread_question_and_a_route_question_with_one_process():
    router, starter = router_with(['{"thread": "mail"}', '{"route": "back"}'])
    newest_line = ThreadLine(datetime(2030, 5, 1, 10, 2), LineAuthor.NOTICE, "Two mails.")
    mail = Thread("mail", newest_line, 1)

    assert router.choose_thread("answer her that Friday works", [mail]) == "mail"
    assert router.route("go back", "alpha", SESSION_NAMES) == Route("back")

    assert len(starter.processes) == 1
    thread_content, route_content = [
        message["message"]["content"] for message in starter.processes[0].messages
    ]
    assert thread_content.startswith("THREAD\n")
    assert "- mail: Two mails." in thread_content
    assert route_content.startswith("ROUTE\n")
    system_prompt = starter.processes[0].command_line[
        starter.processes[0].command_line.index("--system-prompt") + 1
    ]
    assert "For ROUTE:" in system_prompt
    assert "For THREAD:" in system_prompt


def test_a_router_timeout_gives_general():
    router, starter = router_with([None])

    assert router.choose_thread("hm", []) == "general"
    assert starter.processes[0].is_terminated


def test_a_router_that_cannot_start_gives_general():
    router, starter = router_with([None])
    starter.fails = True

    assert router.choose_thread("hm", []) == "general"
    assert router.choose_thread("and now?", []) == "general"


def test_the_process_starts_once_for_several_lines():
    router, starter = router_with(['{"route": "back"}', '{"route": "session"}'])

    router.route("go back to Jarvia", "alpha", SESSION_NAMES)
    router.route("run the tests", "alpha", SESSION_NAMES)

    assert len(starter.processes) == 1


def test_the_process_runs_the_small_model_without_tools():
    router, starter = router_with([])

    command_line = starter.processes[0].command_line

    assert command_line[:4] == ["claude", "-p", "--model", "haiku"]
    assert command_line[command_line.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in command_line
    assert command_line[command_line.index("--setting-sources") + 1] == "project"
    assert "--plugin-dir" not in command_line


def test_no_answer_in_time_gives_the_session_and_a_new_process_for_the_next_line():
    router, starter = router_with([None, '{"route": "back"}'])

    assert router.route("hm", "alpha", SESSION_NAMES) == Route("session")
    assert starter.processes[0].is_terminated
    # Already running, so the next line does not wait for the start.
    assert len(starter.processes) == 2

    assert router.route("go back", "alpha", SESSION_NAMES) == Route("back")
    assert len(starter.processes) == 2


def test_an_error_result_gives_the_session():
    router, starter = router_with([{"type": "result", "is_error": True, "result": "overloaded"}])

    assert router.route("go back", "alpha", SESSION_NAMES) == Route("session")


def test_a_process_that_ended_gives_the_session_and_a_new_process_next_time():
    router, starter = router_with([None, '{"route": "back"}'])
    starter.processes[0].stdout.put(None)

    assert router.route("go back", "alpha", SESSION_NAMES) == Route("session")
    assert router.route("go back", "alpha", SESSION_NAMES) == Route("back")
    assert len(starter.processes) == 2


def test_a_process_that_cannot_start_again_gives_the_session():
    router, starter = router_with([None])
    starter.fails = True

    assert router.route("hm", "alpha", SESSION_NAMES) == Route("session")
    assert router.route("go back", "alpha", SESSION_NAMES) == Route("session")


def test_close_ends_the_process():
    router, starter = router_with([])

    router.close()

    assert starter.processes[0].is_terminated
    assert starter.processes[0].stdin.is_closed


def test_a_process_that_cannot_start_raises_router_unavailable():
    def failing_start(command_line):
        raise FileNotFoundError("no such command: claude")

    router = ClaudeRouter("claude", "haiku", SHORT_TIMEOUT_SECONDS, start_process=failing_start)

    with pytest.raises(RouterUnavailable, match="Could not start claude"):
        router.start()

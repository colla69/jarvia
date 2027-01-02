"""A router that asks a small model through one running `claude` process."""

import contextlib
import json
import logging
import queue
import subprocess
import tempfile
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO, Protocol

from jarvia.claude_brain import environment_for_child_programs
from jarvia.router import FALLBACK_ROUTE, Route, parse_route, router_prompt, router_question
from jarvia.thread_choice import (
    choosable_titles,
    parse_thread_choice,
    thread_prompt,
    thread_question,
)
from jarvia.threads import GENERAL_THREAD, TalkLine, Thread

CLOSE_TIMEOUT_SECONDS = 5
# The first line of each question names its kind, so one process answers both.
ROUTE_QUESTION = "ROUTE"
THREAD_QUESTION = "THREAD"

logger = logging.getLogger(__name__)


class RouterUnavailable(Exception):
    """The `claude` process for the router could not be started."""


class RouterProcess(Protocol):
    """The part of `subprocess.Popen` that the router uses."""

    stdin: IO[str]
    stdout: IO[str]

    def terminate(self) -> None: ...

    def wait(self, timeout: float | None = None) -> int: ...


ProcessStarter = Callable[[list[str]], RouterProcess]


def both_prompts() -> str:
    """The system prompt of the process: the instruction for each kind of question."""
    return "\n".join(
        [
            f"Each message starts with its kind on the first line: {ROUTE_QUESTION} or "
            f"{THREAD_QUESTION}. Follow the instruction for that kind.",
            "",
            f"For {ROUTE_QUESTION}:",
            router_prompt(),
            "",
            f"For {THREAD_QUESTION}:",
            thread_prompt(),
        ]
    )


def router_folder() -> Path:
    """The folder in which the router's `claude` runs: the one for temporary files."""
    return Path(tempfile.gettempdir())


def start_claude_process(command_line: list[str]) -> RouterProcess:
    """Start `claude` in the folder for temporary files, so it finds no project's CLAUDE.md."""
    return subprocess.Popen(
        command_line,
        cwd=router_folder(),
        env=environment_for_child_programs(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        # Jarvia's own error output, so the reason of a failing start reaches the log.
        encoding="utf-8",
        errors="replace",
    )


class ClaudeRouter:
    """Keeps one `claude` process running, and asks it where each line goes and its thread.

    Without an answer within `timeout_seconds`, the route is `session`, the thread is
    `general`, and the next line starts a new process.

    Example:
        router = ClaudeRouter("claude", "haiku", 3.0)
        router.start()
        router.route("go back to Jarvia", "alpha", ["alpha", "beta"])  # Route("back")
        router.close()
    """

    def __init__(
        self,
        command: str,
        model: str,
        timeout_seconds: float,
        start_process: ProcessStarter = start_claude_process,
    ) -> None:
        self._command = command
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._start_process = start_process
        self._process: RouterProcess | None = None
        self._answers: queue.Queue[str | None] = queue.Queue()

    def start(self) -> None:
        """Start the process. Raise `RouterUnavailable` if it cannot start."""
        try:
            self._process = self._start_process(self._command_line())
        except OSError as error:
            raise RouterUnavailable(f"Could not start {self._command}: {error}") from error
        self._answers = queue.Queue()
        threading.Thread(
            target=_read_answers,
            args=(self._process.stdout, self._answers),
            name="router-output",
            daemon=True,
        ).start()

    def route(self, line: str, connected_to: str, session_names: Sequence[str]) -> Route:
        answer = self._answer(ROUTE_QUESTION, router_question(line, connected_to, session_names))
        if answer is None:
            return FALLBACK_ROUTE
        return parse_route(answer, session_names)

    def choose_thread(
        self, line: str, threads: Sequence[Thread], talk: Sequence[TalkLine] = ()
    ) -> str:
        answer = self._answer(THREAD_QUESTION, thread_question(line, threads, talk))
        if answer is None:
            return GENERAL_THREAD
        return parse_thread_choice(answer, choosable_titles(threads))

    def _answer(self, kind: str, question: str) -> str | None:
        """The model's answer to one question, or None if it gave none in time."""
        try:
            if self._process is None:
                self.start()
            self._send(f"{kind}\n{question}")
            answer = self._answers.get(timeout=self._timeout_seconds)
        except (RouterUnavailable, OSError, queue.Empty):
            logger.warning("router_gave_no_answer", exc_info=True)
            self._start_anew()
            return None
        if answer is None:
            logger.warning("router_process_ended")
            self._start_anew()
        return answer

    def close(self) -> None:
        self._end_process()

    def _start_anew(self) -> None:
        """Replace the process now, so the next line does not also wait for `claude` to start."""
        self._end_process()
        try:
            self.start()
        except RouterUnavailable:
            # The next line tries again.
            logger.warning("router_not_started_again", exc_info=True)

    def _command_line(self) -> list[str]:
        return [
            self._command,
            "-p",
            "--model",
            self._model,
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            # `claude -p` writes stream-json only with this.
            "--verbose",
            "--system-prompt",
            both_prompts(),
            "--tools",
            "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            # Only the settings of the empty folder it runs in: none of the owner's plugins,
            # hooks or CLAUDE.md, which could ask for more than one line of JSON.
            "--setting-sources",
            "project",
        ]

    def _send(self, text: str) -> None:
        user_message = {
            "type": "user",
            "message": {"role": "user", "content": text},
            "parent_tool_use_id": None,
        }
        self._process.stdin.write(json.dumps(user_message) + "\n")
        self._process.stdin.flush()

    def _end_process(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        with contextlib.suppress(OSError):
            process.stdin.close()
        # A late answer must not become the answer to the next line.
        process.terminate()
        try:
            process.wait(CLOSE_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            logger.warning("router_process_did_not_end")


def _read_answers(output: IO[str], answers: queue.Queue[str | None]) -> None:
    """Put the text of each result into `answers`, and None when the output ends."""
    try:
        with output:
            for line in output:
                answer = _result_text(line)
                if answer is not None:
                    answers.put(answer)
    except (OSError, ValueError):
        logger.warning("router_output_not_readable", exc_info=True)
    finally:
        answers.put(None)


def _result_text(line: str) -> str | None:
    try:
        message = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(message, dict) or message.get("type") != "result":
        return None
    if message.get("is_error"):
        # Not a route. An empty text makes the route `session`.
        return ""
    result = message.get("result")
    return result if isinstance(result, str) else ""

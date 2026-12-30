"""A brain that hands each question to one running Claude Code session.

The JSON messages are described at https://code.claude.com/docs/en/agent-sdk/typescript.
"""

import contextlib
import json
import os
import subprocess
import tempfile
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import IO, Self

SPOKEN_STYLE = (
    "Your answers are spoken aloud through a headset. Answer in one to three short sentences. "
    "Use no markdown, no lists, no code and no links. If the full detail is long, say where it "
    "is instead of reading it out. Before you do anything that changes something, say what you "
    "are about to do and wait for a yes."
)
CLOSE_TIMEOUT_SECONDS = 5
STDERR_LINES_TO_REPORT = 10

# With one of these set, `claude -p` uses it and ignores the owner's Claude plan login.
_CREDENTIAL_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


class BrainUnavailable(Exception):
    """Claude Code could not answer. The message holds what it reported."""


class ClaudeBrain:
    """Keeps one `claude` process running in a folder and asks it one question at a time."""

    def __init__(self, folder: Path, command: str = "claude", extra_args: Sequence[str] = ()):
        self._folder = folder
        self._command = command
        self._extra_args = tuple(extra_args)
        self._child: subprocess.Popen[str] | None = None
        self._child_stderr: IO[str] | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exception_info: object) -> None:
        self.close()

    def ask(self, text: str) -> Iterator[str]:
        if self._child is None:
            self._start_child()
        question_id = str(uuid.uuid4())
        self._send_question(text, question_id)
        yield from self._answer_pieces(question_id)

    def close(self) -> None:
        if self._child is None:
            return
        self._end_child()
        self._child_stderr.close()

    def _start_child(self) -> None:
        # A file, not a pipe: nobody reads stderr during a turn, and a full pipe would block
        # the child. It stays open as long as the child runs, so no `with` can hold it.
        stderr_file = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")  # noqa: SIM115
        try:
            self._child = subprocess.Popen(
                self._command_line(),
                cwd=self._folder,
                env=_environment_without_credentials(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=stderr_file,
                encoding="utf-8",
            )
        except OSError as error:
            stderr_file.close()
            raise BrainUnavailable(f"Could not start {self._command}: {error}") from error
        self._child_stderr = stderr_file

    def _command_line(self) -> list[str]:
        return [
            self._command,
            "-p",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
            "--include-partial-messages",
            "--append-system-prompt",
            SPOKEN_STYLE,
            *self._extra_args,
        ]

    def _send_question(self, text: str, question_id: str) -> None:
        user_message = {
            "type": "user",
            "message": {"role": "user", "content": text},
            "parent_tool_use_id": None,
            "uuid": question_id,
            # The question gets a turn of its own. By default, Claude Code would answer it
            # inside a turn that is still running, and that turn does not start with its id.
            "priority": "later",
        }
        try:
            self._child.stdin.write(json.dumps(user_message) + "\n")
            self._child.stdin.flush()
        except BrokenPipeError:
            raise self._exit_error() from None

    def _answer_pieces(self, question_id: str) -> Iterator[str]:
        # The output can also hold a turn that a finished background job started, or the rest
        # of an answer that the caller stopped reading. Claude Code names the question on the
        # first event of a turn and on its result, so only the turn of this question is used.
        turn_answers_question = False
        text_block_is_open = False
        while True:
            message = self._read_message()
            question_ids = message.get("user_message_uuids")

            if message["type"] == "result":
                if _ends_turn_of(question_id, message):
                    _raise_for_error(message)
                    return
                turn_answers_question = False
            elif message["type"] == "stream_event":
                if question_ids is not None:
                    turn_answers_question = question_id in question_ids
                if not turn_answers_question:
                    continue
                event = message["event"]
                if _is_text(event):
                    text_block_is_open = True
                    yield event["delta"]["text"]
                elif event["type"] == "content_block_stop" and text_block_is_open:
                    # Without a break, the text before and after a tool call would run
                    # together, and the text before it would wait for the tool to finish.
                    text_block_is_open = False
                    yield "\n"

    def _read_message(self) -> dict:
        line = self._child.stdout.readline()
        if not line:
            raise self._exit_error()
        try:
            return json.loads(line)
        except json.JSONDecodeError as error:
            raise BrainUnavailable(f"{self._command} wrote a line that is not JSON") from error

    def _exit_error(self) -> BrainUnavailable:
        """Clean up after a child that is gone, so the next question starts a new one."""
        self._end_child()
        with self._child_stderr as stderr_file:
            stderr_file.seek(0)
            last_lines = stderr_file.read().splitlines()[-STDERR_LINES_TO_REPORT:]
        return BrainUnavailable("\n".join([f"{self._command} has exited", *last_lines]))

    def _end_child(self) -> None:
        child, self._child = self._child, None
        # Closing stdin first sends any text left in its buffer, which fails if the child is gone.
        with contextlib.suppress(BrokenPipeError):
            child.stdin.close()
        try:
            child.wait(CLOSE_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait()
        child.stdout.close()


def _environment_without_credentials() -> dict[str, str]:
    return {name: value for name, value in os.environ.items() if name not in _CREDENTIAL_VARIABLES}


def _is_text(event: dict) -> bool:
    return event["type"] == "content_block_delta" and event["delta"]["type"] == "text_delta"


def _ends_turn_of(question_id: str, result_message: dict) -> bool:
    question_ids = result_message.get("user_message_uuids")
    if question_ids is not None:
        return question_id in question_ids
    # A turn that a background job started names its origin. A result with neither field comes
    # from a run that broke down, and no other result would follow it.
    return "origin" not in result_message


def _raise_for_error(result_message: dict) -> None:
    if not result_message["is_error"]:
        return
    error_text = result_message.get("result") or "\n".join(result_message.get("errors", []))
    raise BrainUnavailable(error_text or f"Claude Code reported {result_message['subtype']}")

"""A brain that hands each question to one running Claude Code session.

The JSON messages are described at https://code.claude.com/docs/en/agent-sdk/typescript.
"""

import contextlib
import json
import logging
import os
import queue
import subprocess
import sys
import tempfile
import threading
import uuid
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Self

from jarvia.character import character_prompt
from jarvia.sentences import split_into_sentences
from jarvia.voice.system_devices import VARIABLES_FOR_JARVIA_ONLY

CLOSE_TIMEOUT_SECONDS = 5
STDERR_LINES_TO_REPORT = 10
# A turn that Claude Code started by itself and that ends with this mark is not spoken.
NOT_FOR_SPEECH = "[not for speech]"

# With one of these set, `claude -p` uses it and ignores the owner's Claude plan login.
_CREDENTIAL_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")

logger = logging.getLogger(__name__)


class BrainUnavailable(Exception):
    """Claude Code could not answer. The message holds what it reported."""


@dataclass(frozen=True)
class BrainChoice:
    """The model and the effort of the helper. An empty text means what Claude Code uses."""

    model: str = ""
    effort: str = ""

    def arguments(self) -> list[str]:
        model_arguments = ["--model", self.model] if self.model else []
        effort_arguments = ["--effort", self.effort] if self.effort else []
        return [*model_arguments, *effort_arguments]

    def spoken(self) -> str:
        model = self.model or "the default model"
        return model if not self.effort else f"{model} with {self.effort} effort"


class ClaudeBrain:
    """Keeps one `claude` process running in a folder and asks it one question at a time.

    Claude Code also starts turns by itself, for example when a background job has finished.
    `next_notice` returns what it says in those.

    `use_model` changes the model and the effort. The change takes effect before the next
    question: the child that waits ends, and a new one resumes the same session. When the new
    choice fails before its first answer, the brain goes back to the last choice that worked,
    keeps the session, and starts the answer with one sentence that says so.
    """

    def __init__(
        self,
        folder: Path,
        command: str = "claude",
        extra_args: Sequence[str] = (),
        *,
        system_prompt: str | None = None,
        session_file: Path | None = None,
        choice: BrainChoice | None = None,
    ):
        """With a `session_file`, each child continues the session that the file names.

        Without a `choice`, Claude Code picks the model and the effort.
        """
        choice = BrainChoice() if choice is None else choice
        self._folder = folder
        self._session_file = session_file
        # True while a resumed child has not yet ended a turn, so its session may be gone.
        self._resume_is_unconfirmed = False
        # The session of the last answer, for a new child after a change of the model.
        self._last_session_id: str | None = None
        self._command = command
        self._extra_args = tuple(extra_args)
        self._system_prompt = character_prompt() if system_prompt is None else system_prompt
        self._child: subprocess.Popen[str] | None = None
        self._child_stderr: IO[str] | None = None
        self._output: _OutputReader | None = None
        self._notices: queue.Queue[str] = queue.Queue()
        # `use_model` runs in any thread, the questions in another one.
        self._choice_lock = threading.Lock()
        self._wanted_choice = choice
        self._last_offered_choice = choice
        self._child_choice = choice
        # None until a first answer came. Until then, a failed choice goes back to the default.
        self._working_choice: BrainChoice | None = None
        self._child_choice_is_unconfirmed = False
        self._model_name_listeners: list[Callable[[str], None]] = []
        self._answering_model: str | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exception_info: object) -> None:
        self.close()

    def use_model(self, model: str, effort: str) -> None:
        """Answer with this model and effort from the next question on. Call from any thread.

        The same choice again changes nothing, so that a choice that failed is not tried
        again each time the settings file changes.
        """
        choice = BrainChoice(model, effort)
        with self._choice_lock:
            if choice == self._last_offered_choice:
                return
            self._last_offered_choice = choice
            self._wanted_choice = choice

    def follow_model_name(self, listener: Callable[[str], None]) -> None:
        """Call `listener` with the name of the model each time Claude Code names it."""
        self._model_name_listeners.append(listener)
        if self._answering_model is not None:
            listener(self._answering_model)

    @property
    def answering_model(self) -> str | None:
        """The name of the model that Claude Code said it uses, or None before it said so."""
        return self._answering_model

    def ask(self, text: str) -> Iterator[str]:
        any_piece_yielded = False
        try:
            for piece in self._ask_in_the_same_session(text):
                any_piece_yielded = True
                yield piece
        except BrainUnavailable as error:
            if any_piece_yielded or not self._new_choice_failed_at_start():
                raise
            failed_choice = self._child_choice
            logger.warning("helper_model_not_started: %s", error)
            kept_choice = self._go_back_to_working_choice()
            yield _choice_failed_sentence(failed_choice, kept_choice)
            yield from self._ask_in_the_same_session(text)

    def _ask_in_the_same_session(self, text: str) -> Iterator[str]:
        any_piece_yielded = False
        try:
            for piece in self._ask_once(text):
                any_piece_yielded = True
                yield piece
        except BrainUnavailable:
            if any_piece_yielded or not self._resumed_child_exited_at_start():
                raise
            # Claude Code may have deleted the saved session, so a new one answers instead.
            logger.warning("helper_session_not_resumed")
            self._forget_session()
            yield from self._ask_once(text)

    def _ask_once(self, text: str) -> Iterator[str]:
        if self._child is not None and self._output.has_ended():
            logger.warning("claude_exited_between_questions: %s", self._exit_error())
        if self._child is not None and self._wants_another_choice():
            if self._output.turn_is_open():
                # The child works on something of its own, so the change waits for a later
                # question.
                logger.info("helper_model_change_waits")
            else:
                self._replace_child()
        if self._child is None:
            self._start_child()
        self._output.discard_leftovers()
        question_id = str(uuid.uuid4())
        self._send_question(text, question_id)
        yield from self._answer_pieces(question_id)

    def next_notice(self, timeout: float) -> str | None:
        try:
            return self._notices.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        if self._child is None:
            return
        self._end_child()
        self._child_stderr.close()

    def _resumed_child_exited_at_start(self) -> bool:
        # A new model that fails must not look like a lost session: a new session would lose
        # the talk.
        return (
            self._child is None
            and self._resume_is_unconfirmed
            and not self._child_choice_is_unconfirmed
        )

    def _new_choice_failed_at_start(self) -> bool:
        return self._child_choice_is_unconfirmed

    def _wants_another_choice(self) -> bool:
        with self._choice_lock:
            return self._wanted_choice != self._child_choice

    def _replace_child(self) -> None:
        """End the child that waits, so that the next one starts with the wanted choice."""
        self._end_child()
        self._child_stderr.close()

    def _go_back_to_working_choice(self) -> BrainChoice:
        """Want the last choice that answered, or the default before any answer. Give it."""
        if self._child is not None:
            self._replace_child()
        kept_choice = self._choice_to_fall_back_to()
        with self._choice_lock:
            self._wanted_choice = kept_choice
        self._child_choice_is_unconfirmed = False
        return kept_choice

    def _choice_to_fall_back_to(self) -> BrainChoice:
        return BrainChoice() if self._working_choice is None else self._working_choice

    def _start_child(self) -> None:
        session_id = self._session_to_resume()
        with self._choice_lock:
            choice = self._wanted_choice
        # A file, not a pipe: nobody reads stderr during a turn, and a full pipe would block
        # the child. It stays open as long as the child runs, so no `with` can hold it.
        stderr_file = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")  # noqa: SIM115
        try:
            self._child = subprocess.Popen(
                self._command_line(session_id, choice),
                cwd=self._folder,
                env=_child_environment(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=stderr_file,
                encoding="utf-8",
                # A damaged character must not end the thread that reads the output.
                errors="replace",
            )
        except OSError as error:
            stderr_file.close()
            raise BrainUnavailable(f"Could not start {self._command}: {error}") from error
        self._child_stderr = stderr_file
        self._resume_is_unconfirmed = session_id is not None
        self._child_choice = choice
        # Before the first answer, a model or an effort from the settings is untested too, and
        # its failure must not delete the session.
        self._child_choice_is_unconfirmed = choice != self._choice_to_fall_back_to()
        self._output = _OutputReader(
            self._child.stdout, self._notices, self._command, self._report_model_name
        )
        self._output.start()

    def _report_model_name(self, model_name: str) -> None:
        self._answering_model = model_name
        for listener in self._model_name_listeners:
            listener(model_name)

    def _session_to_resume(self) -> str | None:
        """The session that a new child continues, or None for a new session.

        Without a session file, the brain still keeps its own session across a change of the
        model.
        """
        if self._session_file is None:
            return self._last_session_id
        return self._saved_session_id()

    def _command_line(self, session_id: str | None, choice: BrainChoice) -> list[str]:
        resume_arguments = [] if session_id is None else ["--resume", session_id]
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
            self._system_prompt,
            *self._extra_args,
            # After `extra_args`, so that the owner's choice wins over an old `--model` there.
            *choice.arguments(),
            *resume_arguments,
        ]

    def _saved_session_id(self) -> str | None:
        """The id in the session file, or None when there is no valid one."""
        if self._session_file is None:
            return None
        try:
            return str(uuid.UUID(self._session_file.read_text(encoding="utf-8").strip()))
        except (OSError, UnicodeDecodeError, ValueError):
            return None

    def _save_session(self, result_message: dict) -> None:
        session_id = result_message.get("session_id")
        if not isinstance(session_id, str):
            return
        self._last_session_id = session_id
        if self._session_file is None:
            return
        temporary_file = self._session_file.with_name(self._session_file.name + ".new")
        try:
            self._session_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary_file.write_text(session_id, encoding="utf-8")
            # A crash during the write leaves the old file whole.
            os.replace(temporary_file, self._session_file)
        except OSError as error:
            logger.warning("helper_session_not_saved: %s", error)

    def _forget_session(self) -> None:
        self._resume_is_unconfirmed = False
        self._last_session_id = None
        if self._session_file is None:
            return
        try:
            self._session_file.unlink(missing_ok=True)
        except OSError as error:
            logger.warning("helper_session_not_forgotten: %s", error)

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
        # The arrivals can also hold the rest of an answer that the caller stopped reading, so
        # only those of this question are used.
        while True:
            arrival = self._output.next_arrival()
            match arrival:
                case _AnswerPiece() if question_id in arrival.question_ids:
                    yield arrival.text
                case _TurnEnd() if _ends_turn_of(question_id, arrival.result_message):
                    self._resume_is_unconfirmed = False
                    _raise_for_error(arrival.result_message)
                    self._working_choice = self._child_choice
                    self._child_choice_is_unconfirmed = False
                    self._save_session(arrival.result_message)
                    return
                case BrainUnavailable():
                    raise arrival
                case _OutputEnd():
                    raise self._exit_error()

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
        self._output.wait_for_end(CLOSE_TIMEOUT_SECONDS)


@dataclass(frozen=True)
class _AnswerPiece:
    """Text of a turn that answers the questions with these ids."""

    question_ids: Sequence[str]
    text: str


@dataclass(frozen=True)
class _TurnEnd:
    result_message: dict


@dataclass(frozen=True)
class _OutputEnd:
    """The child writes nothing more. This is always the last arrival."""


_Arrival = _AnswerPiece | _TurnEnd | BrainUnavailable | _OutputEnd


class _OutputReader:
    """Reads all output of one child in a thread, and tells answers from notices.

    Claude Code names the question on the first event of a turn and on its result. A turn
    that names no question is one that Claude Code started by itself.
    """

    def __init__(
        self,
        output: IO[str],
        notices: queue.Queue[str],
        command: str,
        on_model_named: Callable[[str], None],
    ) -> None:
        self._output = output
        self._notices = notices
        self._command = command
        self._on_model_named = on_model_named
        self._arrivals: queue.Queue[_Arrival] = queue.Queue()
        self._thread = threading.Thread(target=self._read, name="claude-output", daemon=True)
        # Set by the reading thread, read by the asking one. A bool is safe to share.
        self._turn_is_open = False
        self._turn_question_ids: Sequence[str] | None = None
        self._text_block_is_open = False
        self._unasked_pieces: list[str] = []

    def start(self) -> None:
        self._thread.start()

    def has_ended(self) -> bool:
        return not self._thread.is_alive()

    def turn_is_open(self) -> bool:
        """True while Claude Code works on a turn that has not ended yet."""
        return self._turn_is_open

    def wait_for_end(self, timeout: float) -> None:
        self._thread.join(timeout)

    def next_arrival(self) -> _Arrival:
        return self._arrivals.get()

    def discard_leftovers(self) -> None:
        """Forget what arrived while no question waited, so it cannot fail the next question."""
        while not self._arrivals.empty():
            arrival = self._arrivals.get()
            if isinstance(arrival, _OutputEnd):
                # Without it, the next question would wait forever.
                self._arrivals.put(arrival)
                return

    def _read(self) -> None:
        try:
            with self._output:
                for line in self._output:
                    self._take_line(line)
        finally:
            self._arrivals.put(_OutputEnd())

    def _take_line(self, line: str) -> None:
        # An error goes to the question that waits. If it ended this thread instead, nobody
        # would read the output of a child that still runs.
        try:
            self._take_message(json.loads(line))
        except json.JSONDecodeError:
            self._arrivals.put(BrainUnavailable(f"{self._command} wrote a line that is not JSON"))
        except Exception as error:
            problem = BrainUnavailable(f"{self._command} wrote a message of an unknown shape")
            problem.__cause__ = error
            self._arrivals.put(problem)

    def _take_message(self, message: dict) -> None:
        if message["type"] == "system" and message.get("subtype") == "init":
            self._take_model_name(message.get("model"))
        elif message["type"] == "stream_event":
            self._turn_is_open = True
            question_ids = message.get("user_message_uuids")
            if question_ids is not None:
                self._turn_question_ids = question_ids
            self._take_event(message["event"])
        elif message["type"] == "result":
            self._end_turn(message)

    def _take_event(self, event: dict) -> None:
        if _is_text(event):
            self._text_block_is_open = True
            self._take_text(event["delta"]["text"])
        elif event["type"] == "content_block_stop" and self._text_block_is_open:
            # Without a break, the text before and after a tool call would run together, and
            # the text before it would wait for the tool to finish.
            self._text_block_is_open = False
            self._take_text("\n")

    def _take_text(self, text: str) -> None:
        if self._turn_question_ids is None:
            self._unasked_pieces.append(text)
        else:
            self._arrivals.put(_AnswerPiece(self._turn_question_ids, text))

    def _take_model_name(self, model_name: object) -> None:
        if not isinstance(model_name, str) or not model_name:
            return
        try:
            self._on_model_named(model_name)
        except Exception:
            # The name is only shown. A broken listener must not end the reading.
            logger.exception("model_name_not_reported")

    def _end_turn(self, result_message: dict) -> None:
        self._turn_is_open = False
        unasked_pieces, self._unasked_pieces = self._unasked_pieces, []
        self._turn_question_ids = None
        self._text_block_is_open = False
        if not _is_marked_not_for_speech(unasked_pieces):
            for sentence in split_into_sentences(unasked_pieces):
                self._notices.put(sentence)
        self._arrivals.put(_TurnEnd(result_message))


def _choice_failed_sentence(failed_choice: BrainChoice, kept_choice: BrainChoice) -> str:
    return (
        f"I could not switch to {failed_choice.spoken()}, "
        f"so I stay with {kept_choice.spoken()}.\n"
    )


def _is_marked_not_for_speech(pieces: list[str]) -> bool:
    return "".join(pieces).strip().endswith(NOT_FOR_SPEECH)


def environment_for_child_programs() -> dict[str, str]:
    """The environment of Jarvia without the owner's credentials and Jarvia's own sound devices."""
    left_out = (*_CREDENTIAL_VARIABLES, *VARIABLES_FOR_JARVIA_ONLY)
    return {name: value for name, value in os.environ.items() if name not in left_out}


def _child_environment() -> dict[str, str]:
    environment = environment_for_child_programs()
    environment["PATH"] = _path_with_own_commands_first(environment.get("PATH", os.defpath))
    return environment


def _path_with_own_commands_first(path: str) -> str:
    """Let the brain run the `jarvia` command of this installation, also without an active venv."""
    own_folder = str(Path(sys.executable).parent)
    # An empty path must not leave a separator at the end: the shell would then also search the
    # helper folder, where the helper may write.
    return os.pathsep.join([own_folder, path]) if path else own_folder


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

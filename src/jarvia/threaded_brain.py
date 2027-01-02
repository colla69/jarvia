"""Files the talk in threads, and gives the brain the last lines of the thread of each line."""

import logging
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from jarvia.mood import without_moods
from jarvia.ports import Brain, NoticeSource
from jarvia.sessions import same_name
from jarvia.thread_choice import TALK_LINES_SHOWN
from jarvia.threads import (
    GENERAL_THREAD,
    LineAuthor,
    TalkLine,
    Thread,
    ThreadLine,
    add_line,
    lines_of,
    newest_talk,
    session_thread_title,
    threads,
)

# The brain gets this many earlier lines of the thread before the owner's line.
CONTEXT_LINES = 8
# A newest line of the owner in another thread, younger than this, goes to the brain with its
# answer, so that a wrong thread does not hide what was just said.
LAST_EXCHANGE_SHOWN_FOR = timedelta(minutes=10)

ThreadChooser = Callable[[str, Sequence[Thread], Sequence[TalkLine]], str]
# The session that a request goes to, or None, and the owner's own line in the request.
SessionOfRequest = Callable[[str], tuple[str | None, str]]

_SPEAKER_NAMES = {LineAuthor.OWNER: "you", LineAuthor.JARVIA: "Jarvia", LineAuthor.NOTICE: "notice"}

logger = logging.getLogger(__name__)


def always_general(line: str, threads: Sequence[Thread], talk: Sequence[TalkLine] = ()) -> str:
    """The thread chooser without a router: every line goes to `general`."""
    return GENERAL_THREAD


def no_session(request: str) -> tuple[str | None, str]:
    """Without a connection, no request goes to a session."""
    return None, request


@dataclass(frozen=True)
class _FiledLine:
    """The thread of a line of the owner, and what the inner brain gets before the line."""

    title: str
    context: list[ThreadLine]
    last_exchange: list[TalkLine]


class ThreadedBrain:
    """A brain that files each line of the owner and each answer in the thread of its context.

    A line for a connected session goes to the thread of that session. Any other line goes to
    the thread that `choose_thread` picks, which sees the newest lines of the talk. The inner
    brain gets the last lines of that thread before the line. When the newest exchange of the
    talk is in another thread and is younger than 10 minutes, the inner brain gets it first.
    A request in `unfiled_requests`, such as the opening, is passed on alone.

    Example:
        brain = ThreadedBrain(claude_brain, helper_folder() / "threads", router.choose_thread)
        brain.ask("Answer her that Friday works.")
        # asks "[thread: mail]\\n10:02 notice: Two new mails from Ada.\\n[now]\\nAnswer her ..."
    """

    def __init__(
        self,
        brain: Brain,
        threads_folder: Path,
        choose_thread: ThreadChooser = always_general,
        session_of_request: SessionOfRequest = no_session,
        unfiled_requests: Collection[str] = (),
    ) -> None:
        self._brain = brain
        self._threads_folder = threads_folder
        self._choose_thread = choose_thread
        self._session_of_request = session_of_request
        self._unfiled_requests = unfiled_requests
        if isinstance(brain, NoticeSource):
            self.next_notice = brain.next_notice

    def ask(self, text: str) -> Iterator[str]:
        if text in self._unfiled_requests:
            yield from self._brain.ask(text)
            return
        filed_line = self._file_owner_line(text)
        if filed_line is None:
            yield from self._brain.ask(text)
            return
        answer_pieces = []
        for piece in self._brain.ask(_with_context(filed_line, text)):
            answer_pieces.append(piece)
            yield piece
        # The pieces keep the marks of their moods for the mouth. The thread gets none.
        self._file_answer(filed_line.title, without_moods("".join(answer_pieces)))

    def _file_owner_line(self, text: str) -> _FiledLine | None:
        """The thread of the line and what comes before it. None if the store failed."""
        session_name, owner_line = self._session_of_request(text)
        try:
            talk = newest_talk(self._threads_folder, TALK_LINES_SHOWN)
            if session_name is not None:
                title = session_thread_title(session_name)
            else:
                title = self._choose_thread(owner_line, threads(self._threads_folder), talk)
            context = lines_of(self._threads_folder, title, CONTEXT_LINES)
            add_line(self._threads_folder, title, LineAuthor.OWNER, owner_line)
        except OSError:
            logger.exception("thread_not_written")
            return None
        return _FiledLine(title, context, _last_exchange_elsewhere(talk, title, datetime.now()))

    def _file_answer(self, title: str, answer: str) -> None:
        if not answer.strip():
            return
        try:
            add_line(self._threads_folder, title, LineAuthor.JARVIA, answer)
        except OSError:
            logger.exception("thread_not_written")


def _last_exchange_elsewhere(talk: Sequence[TalkLine], title: str, now: datetime) -> list[TalkLine]:
    """The newest line of the owner and its answer, when they are young and in another thread."""
    owner_positions = [
        position
        for position, talk_line in enumerate(talk)
        if talk_line.line.author is LineAuthor.OWNER
    ]
    if not owner_positions:
        return []
    newest_owner_position = owner_positions[-1]
    owner_line = talk[newest_owner_position]
    if same_name(owner_line.title, title):
        return []
    if now - owner_line.line.said_at >= LAST_EXCHANGE_SHOWN_FOR:
        return []
    answers = [
        talk_line
        for talk_line in talk[newest_owner_position + 1 :]
        if talk_line.line.author is LineAuthor.JARVIA
        and same_name(talk_line.title, owner_line.title)
    ]
    return [owner_line, *answers[:1]]


def _with_context(filed_line: _FiledLine, text: str) -> str:
    parts = []
    if filed_line.last_exchange:
        parts.append(f"[last exchange, thread: {filed_line.last_exchange[0].title}]")
        parts += [_spoken(talk_line.line) for talk_line in filed_line.last_exchange]
    if filed_line.context:
        parts.append(f"[thread: {filed_line.title}]")
        parts += [_spoken(line) for line in filed_line.context]
    if not parts:
        return text
    return "\n".join([*parts, "[now]", text])


def _spoken(line: ThreadLine) -> str:
    return f"{line.said_at:%H:%M} {_SPEAKER_NAMES[line.author]}: {line.text}"

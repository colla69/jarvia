"""Files the talk in threads, and gives the brain the last lines of the thread of each line."""

import logging
from collections.abc import Callable, Collection, Iterator, Sequence
from pathlib import Path

from jarvia.ports import Brain, NoticeSource
from jarvia.threads import (
    GENERAL_THREAD,
    LineAuthor,
    Thread,
    ThreadLine,
    add_line,
    lines_of,
    session_thread_title,
    threads,
)

# The brain gets this many earlier lines of the thread before the owner's line.
CONTEXT_LINES = 8

ThreadChooser = Callable[[str, Sequence[Thread]], str]
# The session that a request goes to, or None, and the owner's own line in the request.
SessionOfRequest = Callable[[str], tuple[str | None, str]]

_SPEAKER_NAMES = {LineAuthor.OWNER: "you", LineAuthor.JARVIA: "Jarvia", LineAuthor.NOTICE: "notice"}

logger = logging.getLogger(__name__)


def always_general(line: str, threads: Sequence[Thread]) -> str:
    """The thread chooser without a router: every line goes to `general`."""
    return GENERAL_THREAD


def no_session(request: str) -> tuple[str | None, str]:
    """Without a connection, no request goes to a session."""
    return None, request


class ThreadedBrain:
    """A brain that files each line of the owner and each answer in the thread of its context.

    A line for a connected session goes to the thread of that session. Any other line goes to
    the thread that `choose_thread` picks. The inner brain gets the last lines of that thread
    before the line. A request in `unfiled_requests`, such as the opening, is passed on alone.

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
        title, context = self._file_owner_line(text)
        answer_pieces = []
        for piece in self._brain.ask(_with_context(title, context, text)):
            answer_pieces.append(piece)
            yield piece
        if title is not None:
            self._file_answer(title, "".join(answer_pieces))

    def _file_owner_line(self, text: str) -> tuple[str | None, list[ThreadLine]]:
        """The thread of the line and its last lines before it. No title if the store failed."""
        session_name, owner_line = self._session_of_request(text)
        try:
            if session_name is not None:
                title = session_thread_title(session_name)
            else:
                title = self._choose_thread(owner_line, threads(self._threads_folder))
            context = lines_of(self._threads_folder, title, CONTEXT_LINES)
            add_line(self._threads_folder, title, LineAuthor.OWNER, owner_line)
        except OSError:
            logger.exception("thread_not_written")
            return None, []
        return title, context

    def _file_answer(self, title: str, answer: str) -> None:
        if not answer.strip():
            return
        try:
            add_line(self._threads_folder, title, LineAuthor.JARVIA, answer)
        except OSError:
            logger.exception("thread_not_written")


def _with_context(title: str | None, context: Sequence[ThreadLine], text: str) -> str:
    if title is None or not context:
        return text
    context_lines = [
        f"{line.said_at:%H:%M} {_SPEAKER_NAMES[line.author]}: {line.text}" for line in context
    ]
    return "\n".join([f"[thread: {title}]", *context_lines, "[now]", text])

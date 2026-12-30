"""The loop that connects the ears, the brain and the mouth."""

import logging
from collections.abc import Iterator

from jarvia.attention import Attention
from jarvia.patience import with_acknowledgement
from jarvia.ports import Brain, Listener, Speaker
from jarvia.sentences import split_into_sentences

FAILED_ANSWER = "Something went wrong. I could not get an answer."
REPLY_TO_ONLY_THE_NAME = "Yes?"

logger = logging.getLogger(__name__)


class _AnswerFailed(Exception):
    """The brain raised an error. The error itself is the cause of this one."""


def run_conversation(
    listener: Listener,
    brain: Brain,
    speaker: Speaker,
    *,
    attention: Attention | None = None,
    acknowledge_after: float | None = None,
    acknowledgement: str = "One moment.",
) -> None:
    """Answer each utterance. With `attention`, answer only those meant for Jarvia.

    With `acknowledge_after`, speak `acknowledgement` when no answer has started after that
    many seconds.
    """

    def answer_pieces(request: str) -> Iterator[str]:
        pieces = _brain_pieces(brain, request)
        if acknowledge_after is None:
            return pieces
        return with_acknowledgement(pieces, acknowledge_after, lambda: speaker.say(acknowledgement))

    while (utterance := listener.next_utterance()) is not None:
        if not utterance.strip():
            continue
        request = utterance if attention is None else attention.meant_for_me(utterance)
        if request is None:
            continue
        sentences = (
            _answer_sentences(answer_pieces(request)) if request else [REPLY_TO_ONLY_THE_NAME]
        )
        for sentence in sentences:
            speaker.say(sentence)
        if attention is not None:
            attention.answered()


def _answer_sentences(pieces: Iterator[str]) -> Iterator[str]:
    # The speaker can also run inside this try, when it speaks the acknowledgement. Its errors
    # are not caught here, so they are never reported as a failed answer.
    try:
        yield from split_into_sentences(pieces)
    except _AnswerFailed as failure:
        # The utterance stays out of the log, because it is the owner's private speech.
        logger.error("brain_failed", exc_info=failure.__cause__)
        yield FAILED_ANSWER


def _brain_pieces(brain: Brain, request: str) -> Iterator[str]:
    try:
        yield from brain.ask(request)
    except Exception as error:
        raise _AnswerFailed from error

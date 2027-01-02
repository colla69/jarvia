"""The loop that connects the ears, the brain and the mouth."""

import logging
import threading
from collections.abc import Callable, Iterator, Sequence
from typing import Self

from jarvia.attention import Attention
from jarvia.mood import Mood, split_mood, without_moods
from jarvia.patience import with_acknowledgement
from jarvia.phrases import varied
from jarvia.ports import Brain, Listener, Speaker
from jarvia.reflexes import Reflex
from jarvia.sentences import split_into_sentences

FAILED_ANSWERS = (
    "Something went wrong. I could not get an answer.",
    "That did not work. I have no answer for you.",
    "Something broke on the way. No answer this time.",
)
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
    acknowledgement: Callable[[], str] = lambda: "One moment.",
    # Quoted, because `threading.Lock` is a function in Python 3.12 and does not support `|`.
    speaking: "threading.Lock | None" = None,
    opening: str | None = None,
    reflexes: Sequence[Reflex] = (),
) -> None:
    """Answer each utterance. With `attention`, answer only those meant for Jarvia.

    With `opening`, ask the brain that text and speak the answer before listening.

    With `acknowledge_after`, speak what `acknowledgement` returns when no answer has started
    after that many seconds. It is called each time, so it can give a new wording.

    Each request is first offered to the `reflexes`, in order. The first that handles it ends
    its way, and the brain does not get it.

    `speaking` is held from the first spoken sentence of an answer to the last one, so another
    thread that takes the same lock never speaks in the middle of an answer.
    """
    speaking_lock = threading.Lock() if speaking is None else speaking

    def answer_pieces(request: str, answer_speaker: Speaker) -> Iterator[str]:
        pieces = _brain_pieces(brain, request)
        if acknowledge_after is None:
            return pieces
        return with_acknowledgement(
            pieces, acknowledge_after, lambda: answer_speaker.say(acknowledgement())
        )

    def answer(request: str) -> None:
        with _UninterruptedSpeaker(speaker, speaking_lock) as answer_speaker:
            sentences = (
                _answer_sentences(answer_pieces(request, answer_speaker))
                if request
                else [REPLY_TO_ONLY_THE_NAME]
            )
            for marked_sentence in sentences:
                mood, rest = split_mood(marked_sentence)
                # A mark after a colon or a quote is not at the start of a sentence; it goes too.
                sentence = without_moods(rest)
                if sentence.strip():
                    answer_speaker.say(sentence, mood)
        if attention is not None:
            attention.answered()

    if opening is not None:
        answer(opening)
    while (utterance := listener.next_utterance()) is not None:
        if not utterance.strip():
            continue
        request = utterance if attention is None else attention.meant_for_me(utterance)
        if request is None:
            continue
        if _is_handled(request, reflexes):
            if attention is not None:
                attention.answered()
            continue
        answer(request)


def _is_handled(request: str, reflexes: Sequence[Reflex]) -> bool:
    for reflex in reflexes:
        try:
            if reflex.handle(request):
                return True
        except Exception:
            # The request stays out of the log. The brain still gets it.
            logger.exception("reflex_failed")
    return False


class _UninterruptedSpeaker:
    """Takes the lock when it first says something, and keeps it until the `with` block ends.

    So the lock stays free while the owner waits for an answer that has not started.
    """

    def __init__(self, speaker: Speaker, speaking: threading.Lock) -> None:
        self._speaker = speaker
        self._speaking = speaking
        self._holds_lock = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exception_info: object) -> None:
        if self._holds_lock:
            self._speaking.release()

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        if not self._holds_lock:
            self._holds_lock = self._speaking.acquire()
        self._speaker.say(text, mood)


def _answer_sentences(pieces: Iterator[str]) -> Iterator[str]:
    # The speaker can also run inside this try, when it speaks the acknowledgement. Its errors
    # are not caught here, so they are never reported as a failed answer.
    try:
        yield from split_into_sentences(pieces)
    except _AnswerFailed as failure:
        # The utterance stays out of the log, because it is the owner's private speech.
        logger.error("brain_failed", exc_info=failure.__cause__)
        yield f"[{Mood.GRAVE.value}] {varied(FAILED_ANSWERS)}"


def _brain_pieces(brain: Brain, request: str) -> Iterator[str]:
    try:
        yield from brain.ask(request)
    except Exception as error:
        raise _AnswerFailed from error

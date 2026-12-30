"""The loop that connects the ears, the brain and the mouth."""

import logging
from collections.abc import Iterator

from jarvia.attention import Attention
from jarvia.ports import Brain, Listener, Speaker
from jarvia.sentences import split_into_sentences

FAILED_ANSWER = "Something went wrong. I could not get an answer."
REPLY_TO_ONLY_THE_NAME = "Yes?"

logger = logging.getLogger(__name__)


def run_conversation(
    listener: Listener, brain: Brain, speaker: Speaker, *, attention: Attention | None = None
) -> None:
    """Answer each utterance. With `attention`, answer only those meant for Jarvia."""
    while (utterance := listener.next_utterance()) is not None:
        if not utterance.strip():
            continue
        request = utterance if attention is None else attention.meant_for_me(utterance)
        if request is None:
            continue
        sentences = _answer_sentences(brain, request) if request else [REPLY_TO_ONLY_THE_NAME]
        for sentence in sentences:
            speaker.say(sentence)
        if attention is not None:
            attention.answered()


def _answer_sentences(brain: Brain, utterance: str) -> Iterator[str]:
    # Only the brain runs inside this try. An error from the speaker is raised in the loop
    # above, so it is never reported as a failed answer.
    try:
        yield from split_into_sentences(brain.ask(utterance))
    except Exception:
        # The utterance stays out of the log, because it is the owner's private speech.
        logger.exception("brain_failed")
        yield FAILED_ANSWER

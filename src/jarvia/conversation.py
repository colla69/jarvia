"""The loop that connects the ears, the brain and the mouth."""

import logging
from collections.abc import Iterator

from jarvia.ports import Brain, Listener, Speaker
from jarvia.sentences import split_into_sentences

FAILED_ANSWER = "Something went wrong. I could not get an answer."

logger = logging.getLogger(__name__)


def run_conversation(listener: Listener, brain: Brain, speaker: Speaker) -> None:
    while (utterance := listener.next_utterance()) is not None:
        if not utterance.strip():
            continue
        for sentence in _answer_sentences(brain, utterance):
            speaker.say(sentence)


def _answer_sentences(brain: Brain, utterance: str) -> Iterator[str]:
    # Only the brain runs inside this try. An error from the speaker is raised in the loop
    # above, so it is never reported as a failed answer.
    try:
        yield from split_into_sentences(brain.ask(utterance))
    except Exception:
        # The utterance stays out of the log, because it is the owner's private speech.
        logger.exception("brain_failed")
        yield FAILED_ANSWER

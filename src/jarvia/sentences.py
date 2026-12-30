"""Cuts a stream of text into sentences, so each one can be spoken as soon as it is complete."""

import re
from collections.abc import Iterable, Iterator

# The whitespace must have arrived: a "." at the end of a piece may still become "3.5".
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


def split_into_sentences(pieces: Iterable[str]) -> Iterator[str]:
    unfinished_text = ""
    for piece in pieces:
        *complete_sentences, unfinished_text = _SENTENCE_BREAK.split(unfinished_text + piece)
        for sentence in complete_sentences:
            yield sentence.strip()

    last_sentence = unfinished_text.strip()
    if last_sentence:
        yield last_sentence

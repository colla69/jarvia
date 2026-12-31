"""Cuts the text of a whole paragraph into sentences.

`jarvia.sentences` cuts at every full stop, because the answers of the helper are short and
plain. A book holds abbreviations such as "Dr." and "e.g.", which must not end a sentence.
"""

import re

# A sentence ends at ".", "!", "?" or "…", with any closing quotes or brackets after it.
_POSSIBLE_BREAK = re.compile(r"(?<=[.!?…])[\"'”’)\]]*\s+")

# Lower case, without the full stop. "etc." is missing on purpose: it often ends a sentence.
_ABBREVIATIONS = frozenset(
    {"dr", "mr", "mrs", "ms", "prof", "st", "jr", "sr", "vs", "e.g", "i.e", "cf", "vol"}
)


def sentences_in(paragraph: str) -> list[str]:
    sentences: list[str] = []
    unfinished = ""
    position = 0
    for possible_break in _POSSIBLE_BREAK.finditer(paragraph):
        unfinished += paragraph[position : possible_break.end()]
        position = possible_break.end()
        if _ends_a_sentence(unfinished, paragraph[position:]):
            sentences.append(unfinished.strip())
            unfinished = ""
    unfinished += paragraph[position:]
    if unfinished.strip():
        sentences.append(unfinished.strip())
    return sentences


def _ends_a_sentence(text_before: str, text_after: str) -> bool:
    # A sentence never starts with a small letter, as in "e.g. a hammer" or "no. and".
    if text_after[:1].islower():
        return False
    last_word = text_before.split()[-1].rstrip("\"'”’)]")
    if not last_word.endswith("."):
        return True
    word = last_word[:-1].lstrip("\"'“‘([")
    # "No." is a number only before a digit, as in "No. 5". Otherwise it is the answer.
    if word.lower() == "no":
        return not text_after[:1].isdigit()
    # A single capital is an initial, as in "A. B. Sample", but "I." is the word I.
    is_initial = len(word) == 1 and word.isupper() and word != "I"
    return word.lower() not in _ABBREVIATIONS and not is_initial

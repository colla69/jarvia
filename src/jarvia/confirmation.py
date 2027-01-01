"""Says whether the owner's words are a yes. The books use it for their own question."""

import unicodedata

_YES_BEGINNINGS = tuple(
    tuple(phrase.split())
    for phrase in [
        "yes",
        "yeah",
        "yep",
        "do it",
        "go ahead",
        "go on",
        "ok",
        "okay",
        "sure",
        "please do",
        "confirmed",
        "ja",
        "mach",
        "sì",
        "si",
        "vai",
    ]
)
_WORDS_OF_A_NO = frozenset({"no", "not", "dont", "stop", "wait", "nein", "nicht", "non"})
_APOSTROPHES = str.maketrans("", "", "'’‘`")


def is_yes(utterance: str) -> bool:
    text = unicodedata.normalize("NFC", utterance).lower().translate(_APOSTROPHES)
    words = "".join(character if character.isalnum() else " " for character in text).split()
    if not _WORDS_OF_A_NO.isdisjoint(words):
        return False
    return any(tuple(words[: len(beginning)]) == beginning for beginning in _YES_BEGINNINGS)

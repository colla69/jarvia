"""Cleans the text that whisper returns, which invents words when nobody speaks."""

import math
import re

# The shortest utterance from the recorder is about 1.4 s: 0.3 s before the speech, 0.3 s of
# speech and the pause of 0.8 s that ends it. A cough of that length must still count.
VERY_SHORT_SECONDS = 2.0

# What whisper invents, and up to which length of the sound it counts as invented.
_INVENTED_TEXTS = (
    # [BLANK_AUDIO], (wind blowing), and music notes alone
    (re.compile(r"(\[[^\]]*\]|\([^)]*\)|[♩♪♫♬]|\s)+"), math.inf),
    # Words that are sung: ♪ la la la ♪
    (re.compile(r"[♩♪♫♬].*[♩♪♫♬]", re.DOTALL), math.inf),
    (re.compile(r"you[.!?]?", re.IGNORECASE), VERY_SHORT_SECONDS),
    (re.compile(r"thank you[.!?]?", re.IGNORECASE), VERY_SHORT_SECONDS),
)


def clean_heard_text(text: str, sound_seconds: float) -> str:
    """The text without outer whitespace, or "" if whisper only invented it."""
    stripped_text = text.strip()
    for pattern, longest_seconds in _INVENTED_TEXTS:
        if sound_seconds <= longest_seconds and pattern.fullmatch(stripped_text):
            return ""
    return stripped_text

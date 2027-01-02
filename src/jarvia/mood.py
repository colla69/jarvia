"""The mood of a sentence, which the brain marks at its start, such as `[grave] The build broke.`

The mark tells the mouth how to speak the sentence. It is never spoken and never shown.
"""

import re
from enum import Enum


class Mood(Enum):
    PLAIN = "plain"
    LIGHT = "light"
    GRAVE = "grave"
    URGENT = "urgent"


_MARKED_MOODS = (Mood.LIGHT, Mood.GRAVE, Mood.URGENT)
_MOOD_NAMES = "|".join(mood.value for mood in _MARKED_MOODS)
# A mark stands at the start or after a space. A bracket followed by "(" is a Markdown link,
# such as `[light](https://example.org)`, and stays.
_MARK = re.compile(rf"(?<!\S)\[({_MOOD_NAMES})\](?!\()[ \t]*", re.IGNORECASE)
_MARK_AT_THE_START = re.compile(rf"\s*\[({_MOOD_NAMES})\](?!\()\s*", re.IGNORECASE)


def split_mood(sentence: str) -> tuple[Mood, str]:
    """The mood of the sentence and the sentence without its mark. No mark is `PLAIN`.

        split_mood("[grave] The build broke.")  # (Mood.GRAVE, "The build broke.")
    """
    mark = _MARK_AT_THE_START.match(sentence)
    if mark is None:
        return Mood.PLAIN, sentence
    return Mood(mark.group(1).lower()), sentence[mark.end() :]


def without_moods(text: str) -> str:
    """The text of several sentences without the marks of their moods."""
    return _MARK.sub("", text)

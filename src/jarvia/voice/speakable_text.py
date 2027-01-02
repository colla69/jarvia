"""Prepares text for the speech engine, so that it speaks words and not marks."""

import re
from collections.abc import Callable


def _last_part_of_path(match: re.Match) -> str:
    return match.group(0).rstrip("/").rsplit("/", 1)[-1]


def _words_of_code(match: re.Match) -> str:
    return re.sub(r"_+", " ", match.group(1))


def _marked_words(match: re.Match) -> str:
    """The words between the marks, from whichever of the two forms matched."""
    return match.group(1) or match.group(2)


# Each rule: what to find, and what it becomes. The rules apply from top to bottom, so a rule
# sees the text that the rules above it left. A link is handled before a path, because a URL
# holds slashes too.
SPEAKABLE_TEXT_RULES: list[tuple[re.Pattern, str | Callable[[re.Match], str]]] = [
    # A fence line of a code block: ```python
    (re.compile(r"^\s*```.*$", re.MULTILINE), ""),
    # A Markdown link keeps its text: [the docs](https://example.org)
    (re.compile(r"\[([^\]]*)\]\([^)]*\)"), r"\1"),
    # A URL: https://example.org/page. It ends on a letter, digit or slash, so that a full stop
    # or a bracket after it stays.
    (re.compile(r"\b(?:https?://|www\.)\S*[\w/]"), "a link"),
    # A path that starts at a folder: /tmp/notes.txt, ~/notes.txt, ./notes/. A path ends on a
    # letter or digit, so that the full stop of a sentence stays.
    (re.compile(r"(?<![\w/])(?:~|\.\.?)?/(?:[\w.-]+/)*[\w.-]*\w/?"), _last_part_of_path),
    # A path with at least two slashes that ends on a file extension or a slash:
    # src/jarvia/cli.py, src/jarvia/. Without that sign it is no path: "and/or", "yes/no/maybe"
    # and the date 31/12/2026 stay.
    (
        re.compile(r"(?<![\w/])[\w.-]+/(?:[\w.-]+/)+(?:[\w.-]*\.[A-Za-z]\w*)?(?![\w/])"),
        _last_part_of_path,
    ),
    # Code in backticks is spoken as its words: `split_into_sentences`
    (re.compile(r"`([^`]*)`"), _words_of_code),
    # Bold: **word** or __word__
    (re.compile(r"\*\*(.+?)\*\*|__(.+?)__"), _marked_words),
    # Italic: *word* or _word_, but not snake_case
    (re.compile(r"(?<![\w*])\*(\S.*?)\*(?![\w*])|(?<!\w)_(\S.*?)_(?!\w)"), _marked_words),
    # The # before a number: issue #229. Other numbers, such as 11:58, 68 %, 2.4.0 and 1,000,
    # stay as digits, because Piper reads them aloud by itself.
    (re.compile(r"(?<![\w#&])#(?=\d)"), ""),
    # A heading: ## Title
    (re.compile(r"^\s*#{1,6}\s+", re.MULTILINE), ""),
    # A list item or a quote: - item, * item, 1. item, > quote
    (re.compile(r"^\s*(?:[-*+]|\d+\.|>)\s+", re.MULTILINE), ""),
    # An emoji, such as the watch and the hourglass from U+2300 to U+23FF, and the variation
    # mark U+FE0F and the joiner U+200D that build one
    (re.compile("[\U0001f000-\U0001faff⌀-⏿☀-➿⬀-⯿️‍]"), ""),
    # The spaces that removed marks leave
    (re.compile(r"[ \t]+"), " "),
    (re.compile(r"\s*\n\s*"), "\n"),
]


def speakable_text(text: str) -> str:
    """The text without Markdown marks, URLs, full paths and emoji. Empty stays empty."""
    for pattern, replacement in SPEAKABLE_TEXT_RULES:
        text = pattern.sub(replacement, text)
    return text.strip()

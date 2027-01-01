"""Turns the links in a line into rich text for the window, in plain Python without Qt."""

import html
import re

# An address may hold one level of brackets, such as https://example.org/a_(b).
_ADDRESS = r"(?:[^\s()<>\"]|\([^\s()<>\"]*\))+"
# A Markdown link: [the words](https://example.org)
_MARKDOWN_LINK = re.compile(r"\[([^\]\n]+)\]\((" + _ADDRESS + r")\)")
# A bare web address. The sign check below drops what does not belong to its end.
_BARE_ADDRESS = re.compile(r"https?://" + _ADDRESS)
_MARKDOWN_LINK_OR_BARE_ADDRESS = re.compile(
    "|".join([_MARKDOWN_LINK.pattern, _BARE_ADDRESS.pattern])
)
# A sentence sign after a bare address ends the sentence, not the address.
_SIGNS_AFTER_AN_ADDRESS = ".,;:!?"
_WEB_SCHEMES = ("http://", "https://")


def text_with_links(text: str, link_colour: str) -> str:
    """The text as rich text: each web address a link, everything else shown as it is.

    Example:
        text_with_links("See [issue 42](https://example.org/42).", style.LINK)
    """
    parts = []
    position = 0
    for match in _MARKDOWN_LINK_OR_BARE_ADDRESS.finditer(text):
        words, address, length = _link_at(match)
        if address is None:
            continue
        parts.append(_escaped(text[position : match.start()]))
        parts.append(_anchor(words, address, link_colour))
        position = match.start() + length
    parts.append(_escaped(text[position:]))
    return "".join(parts)


def text_without_links(text: str) -> str:
    """The text with each Markdown link cut to its words. A bare address stays."""
    return _MARKDOWN_LINK.sub(r"\1", text)


def _link_at(match: re.Match) -> tuple[str, str | None, int]:
    """The words, the web address and the length that the link takes in the text.

    The address is None when the match is no web address, such as `file:` or `javascript:`.
    """
    markdown_words, markdown_address = match.group(1), match.group(2)
    if markdown_words is not None:
        if not markdown_address.startswith(_WEB_SCHEMES):
            return "", None, 0
        return markdown_words, markdown_address, len(match.group(0))
    address = _without_signs_at_the_end(match.group(0))
    return address, address, len(address)


def _without_signs_at_the_end(address: str) -> str:
    while address and _ends_with_a_sign_after_the_address(address):
        address = address[:-1]
    return address


def _ends_with_a_sign_after_the_address(address: str) -> bool:
    last = address[-1]
    unpaired_bracket = last == ")" and address.count("(") < address.count(")")
    return last in _SIGNS_AFTER_AN_ADDRESS or unpaired_bracket


def _anchor(words: str, address: str, link_colour: str) -> str:
    escaped_address = html.escape(address)
    return f'<a href="{escaped_address}" style="color: {link_colour};">{_escaped(words)}</a>'


def _escaped(text: str) -> str:
    # Quotes need no escape outside an attribute.
    return html.escape(text, quote=False).replace("\n", "<br>")

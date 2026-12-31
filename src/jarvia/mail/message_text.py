"""Turns a mail into plain text that the brain can sum up or read aloud."""

import re
from datetime import datetime
from email.message import EmailMessage
from html.parser import HTMLParser

LONGEST_TEXT_CHARACTERS = 4000
CUT_NOTE = f"[The text was cut after {LONGEST_TEXT_CHARACTERS} characters.]"

# A line that starts an earlier mail below the new text, in English, German or Italian.
_START_OF_QUOTED_MAIL = re.compile(
    r"^(On .+ wrote:|Am .+ schrieb .+:|Il .+ ha scritto:|-+ ?Original Message ?-+"
    r"|-+ ?Ursprüngliche Nachricht ?-+|-+ ?Messaggio originale ?-+)\s*$",
    re.IGNORECASE,
)
# By custom, a signature starts below a line with two dashes and a space.
_SIGNATURE_LINE = "-- "


def mail_text(message: EmailMessage) -> str:
    """The new text of the mail, without quoted mails or a signature, and its attachments named.

    The text is cut to `LONGEST_TEXT_CHARACTERS`, with a note when it was cut.
    """
    text = _new_text(message)
    if len(text) > LONGEST_TEXT_CHARACTERS:
        text = text[:LONGEST_TEXT_CHARACTERS].rstrip() + "\n" + CUT_NOTE
    attachment_names = [part.get_filename() or "(no name)" for part in message.iter_attachments()]
    if attachment_names:
        text += "\n\nAttachments: " + ", ".join(attachment_names)
    return text


def age_in_words(sent_at: datetime, now: datetime) -> str:
    seconds = (now - sent_at).total_seconds()
    if seconds < 60:
        return "just now"
    for unit, unit_seconds, longest in [
        ("minute", 60, 60),
        ("hour", 3600, 24),
        ("day", 86400, 14),
        ("week", 7 * 86400, 9),
        ("month", 30 * 86400, 12),
    ]:
        count = int(seconds // unit_seconds)
        if count < longest:
            return _count_ago(count, unit)
    return _count_ago(int(seconds // (365 * 86400)), "year")


def _count_ago(count: int, unit: str) -> str:
    return f"{count} {unit} ago" if count == 1 else f"{count} {unit}s ago"


def _new_text(message: EmailMessage) -> str:
    body = message.get_body(preferencelist=("plain", "html"))
    if body is None:
        return "(The mail has no text.)"
    content = _content(body)
    is_html = body.get_content_subtype() == "html"
    new_text = _without_quotes_and_signature(
        _text_of_html(content, skips_quotes=True) if is_html else content
    )
    # A forwarded mail is all quote. Then the quote is the text.
    whole_text = _text_of_html(content, skips_quotes=False) if is_html else content.strip()
    return new_text or whole_text or "(The mail has no text.)"


def _content(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except (LookupError, ValueError):
        # An unknown or wrong character set: show what can be read.
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", "replace")


def _without_quotes_and_signature(text: str) -> str:
    kept_lines = []
    for line in text.splitlines():
        if line == _SIGNATURE_LINE or _START_OF_QUOTED_MAIL.match(line.strip()):
            break
        if not line.lstrip().startswith(">"):
            kept_lines.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip()


def _text_of_html(html: str, skips_quotes: bool) -> str:
    parser = _HtmlTextParser(skips_quotes)
    parser.feed(html)
    parser.close()
    return parser.text()


class _HtmlTextParser(HTMLParser):
    """Keeps the text of an HTML mail. Leaves out scripts, styles, quotes and signatures."""

    _SKIPPED_TAGS = frozenset({"script", "style", "head", "title"})
    # The classes that mail programs such as Gmail and Outlook give to a quote or a signature.
    _SKIPPED_CLASSES = re.compile(r"gmail_quote|gmail_signature|moz-cite-prefix|moz-signature")
    _BREAKING_TAGS = frozenset({"br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "table"})
    _VOID_TAGS = frozenset({"br", "img", "hr", "meta", "link", "input", "wbr", "col", "area"})

    def __init__(self, skips_quotes: bool) -> None:
        super().__init__(convert_charrefs=True)
        self._skips_quotes = skips_quotes
        self._pieces: list[str] = []
        # The open tags from the first skipped one inward. Empty while text is kept.
        self._skipped_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._VOID_TAGS:
            if tag == "br" and not self._skipped_tags:
                self._pieces.append("\n")
            return
        classes = " ".join(value or "" for name, value in attrs if name in {"class", "id"})
        is_quote = tag == "blockquote" or self._SKIPPED_CLASSES.search(classes) is not None
        if self._skipped_tags or tag in self._SKIPPED_TAGS or (is_quote and self._skips_quotes):
            self._skipped_tags.append(tag)
        elif tag in self._BREAKING_TAGS:
            self._pieces.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._skipped_tags:
            if tag in self._skipped_tags:
                # Close everything up to this tag, as a browser does with a forgotten end tag.
                while self._skipped_tags.pop() != tag:
                    pass
            return
        if tag in self._BREAKING_TAGS:
            self._pieces.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skipped_tags:
            self._pieces.append(data)

    def text(self) -> str:
        all_text = "".join(self._pieces)
        lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in all_text.splitlines()]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

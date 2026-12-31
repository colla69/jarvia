"""The inbox of one mail account, read over IMAP with TLS. Nothing here changes a mail."""

import email
import email.policy
import imaplib
import re
import ssl
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from typing import Protocol

from jarvia.settings.mail import MailAccount

IMAP_TLS_PORT = 993
NETWORK_TIMEOUT_SECONDS = 20
INBOX = "INBOX"


class MailboxError(Exception):
    """The mailbox cannot be reached or read. The message never holds a password."""


@dataclass(frozen=True)
class MailSummary:
    """One line of a list of mails."""

    number: int
    sender_name: str
    subject: str
    sent_at: datetime


class Mailbox(Protocol):
    """The inbox of one account. `number` is the stable IMAP UID of a mail in the inbox."""

    def unread_summaries(self, limit: int) -> list[MailSummary]:
        """The newest unread mails, at most `limit`, newest first."""
        ...

    def matching_summaries(self, words: str, limit: int) -> list[MailSummary]:
        """The newest mails that hold the words, at most `limit`, newest first."""
        ...

    def message(self, number: int) -> EmailMessage | None:
        """The whole mail, or None if the inbox has no mail with this number."""
        ...

    def close(self) -> None: ...


def sign_in(account: MailAccount, password: str) -> "ImapMailbox":
    """Sign in to the account's IMAP server over TLS. Raise `MailboxError` if that fails."""
    try:
        connection = imaplib.IMAP4_SSL(
            account.imap_host,
            IMAP_TLS_PORT,
            ssl_context=ssl.create_default_context(),
            timeout=NETWORK_TIMEOUT_SECONDS,
        )
    except (OSError, imaplib.IMAP4.error) as error:
        raise MailboxError(f"{account.imap_host} cannot be reached: {error}") from None
    try:
        connection.login(account.address, password)
        # Read-only, so that reading a mail does not mark it as read.
        _check(connection.select(INBOX, readonly=True), "the inbox cannot be opened")
    except (OSError, imaplib.IMAP4.error) as error:
        _logout_quietly(connection)
        reason = _server_text(error)
        # A server could repeat what it got. Never let the password reach an output.
        raise MailboxError(reason.replace(password, "***") if password else reason) from None
    return ImapMailbox(connection)


class ImapMailbox:
    def __init__(self, connection: imaplib.IMAP4) -> None:
        self._connection = connection

    def unread_summaries(self, limit: int) -> list[MailSummary]:
        return self._summaries(self._search("UNSEEN"), limit)

    def matching_summaries(self, words: str, limit: int) -> list[MailSummary]:
        # A literal carries the words as they are, with quotes or letters beyond ASCII.
        self._connection.literal = words.encode("utf-8")
        return self._summaries(self._search("CHARSET", "UTF-8", "TEXT"), limit)

    def message(self, number: int) -> EmailMessage | None:
        # PEEK: reading the mail does not mark it as read.
        parts = self._fetch(str(number), "(BODY.PEEK[])")
        if not parts:
            return None
        return _parsed(parts[0][1])

    def close(self) -> None:
        _logout_quietly(self._connection)

    def _search(self, *criteria: str) -> list[int]:
        data = self._command("search", lambda: self._connection.uid("SEARCH", *criteria))
        return [int(number) for number in b" ".join(data).split()]

    def _summaries(self, numbers: Sequence[int], limit: int) -> list[MailSummary]:
        # A higher UID came into the inbox later.
        newest_numbers = sorted(numbers)[-limit:] if limit > 0 else []
        if not newest_numbers:
            return []
        number_set = ",".join(str(number) for number in newest_numbers)
        parts = self._fetch(number_set, "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        summaries = [_summary(head, header) for head, header in parts]
        return sorted(summaries, key=lambda summary: summary.sent_at, reverse=True)

    def _fetch(self, number_set: str, what: str) -> list[tuple[bytes, bytes]]:
        data = self._command("fetch", lambda: self._connection.uid("FETCH", number_set, what))
        # imaplib gives a pair of head and content for each mail, then a text with the rest of
        # the head, where some servers put the UID.
        mails: list[tuple[bytes, bytes]] = []
        for item in data:
            if isinstance(item, tuple):
                mails.append((item[0], item[1]))
            elif isinstance(item, bytes) and mails:
                head, content = mails[-1]
                mails[-1] = (head + b" " + item, content)
        return mails

    def _command(self, name: str, call) -> list:
        try:
            return _check(call(), f"the {name} failed")
        except (OSError, imaplib.IMAP4.error) as error:
            raise MailboxError(f"the {name} failed: {_server_text(error)}") from None


def _check(response: tuple[str, list], problem: str) -> list:
    status, data = response
    if status != "OK":
        detail = b" ".join(item for item in data if isinstance(item, bytes)).decode(
            "utf-8", "replace"
        )
        raise MailboxError(f"{problem}: {detail}")
    return data


def _summary(head: bytes, header: bytes) -> MailSummary:
    number = re.search(rb"UID (\d+)", head)
    message = _parsed(header)
    return MailSummary(
        number=int(number[1]) if number else 0,
        sender_name=sender_name(message),
        subject=str(message.get("Subject", "")).strip() or "(no subject)",
        sent_at=sent_at(message),
    )


def sender_name(message: EmailMessage) -> str:
    sender = message.get("From")
    addresses = getattr(sender, "addresses", ())
    if addresses:
        return addresses[0].display_name or addresses[0].addr_spec
    return str(sender or "").strip() or "(unknown sender)"


def sent_at(message: EmailMessage) -> datetime:
    """When the mail was sent. A mail without a readable date counts as very old."""
    try:
        moment = parsedate_to_datetime(str(message.get("Date", "")))
    except (TypeError, ValueError):
        return datetime.fromtimestamp(0, UTC)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _parsed(data: bytes) -> EmailMessage:
    return email.message_from_bytes(data, policy=email.policy.default)


def _server_text(error: Exception) -> str:
    text = error.args[0] if error.args else error
    if isinstance(text, bytes):
        return text.decode("utf-8", "replace")
    return str(text)


def _logout_quietly(connection: imaplib.IMAP4) -> None:
    try:
        connection.logout()
    except (OSError, imaplib.IMAP4.error):
        # The connection is gone anyway.
        return

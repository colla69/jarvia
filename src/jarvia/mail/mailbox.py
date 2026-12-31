"""The inbox of one mail account, over IMAP with TLS.

Reading never marks a mail as read. Each change touches one mail, and nothing here deletes a
mail for good: `trash` moves it to the provider's trash folder.
"""

import email
import email.policy
import imaplib
import re
import ssl
import time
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

# The marks of RFC 6154 that a server gives its special folders in the list of folders.
# Gmail marks its "All Mail" with \All: a mail moved there leaves the inbox and stays.
ARCHIVE_FOLDER_MARKS = ("\\Archive", "\\All")
TRASH_FOLDER_MARKS = ("\\Trash",)
SENT_FOLDER_MARKS = ("\\Sent",)

_LISTED_FOLDER = re.compile(r'\((?P<marks>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)')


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

    def has_message(self, number: int) -> bool: ...

    def archive(self, number: int) -> None:
        """Move the mail out of the inbox into the archive folder."""
        ...

    def trash(self, number: int) -> None:
        """Move the mail into the trash folder. The provider deletes it later, not Jarvia."""
        ...

    def mark_read(self, number: int) -> None: ...

    def mark_unread(self, number: int) -> None: ...

    def save_sent(self, message: EmailMessage) -> None:
        """Put a copy of a sent mail into the sent folder."""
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
        self._is_open_for_changes = False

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

    def has_message(self, number: int) -> bool:
        return number in self._search("UID", str(number))

    def archive(self, number: int) -> None:
        self._move(number, self._folder_marked(ARCHIVE_FOLDER_MARKS, "archive"))

    def trash(self, number: int) -> None:
        self._move(number, self._folder_marked(TRASH_FOLDER_MARKS, "trash"))

    def mark_read(self, number: int) -> None:
        self._change_seen_mark(number, "+FLAGS")

    def mark_unread(self, number: int) -> None:
        self._change_seen_mark(number, "-FLAGS")

    def save_sent(self, message: EmailMessage) -> None:
        folder = self._folder_marked(SENT_FOLDER_MARKS, "sent")
        content = message.as_bytes(policy=email.policy.SMTP)
        self._command(
            "copy to the sent folder",
            lambda: self._connection.append(folder, "(\\Seen)", time.time(), content),
        )

    def close(self) -> None:
        _logout_quietly(self._connection)

    def _change_seen_mark(self, number: int, change: str) -> None:
        self._open_for_changes()
        self._command(
            "mark", lambda: self._connection.uid("STORE", str(number), change, "(\\Seen)")
        )

    def _move(self, number: int, folder: str) -> None:
        self._open_for_changes()
        self._command("move", lambda: self._connection.uid("MOVE", str(number), folder))

    def _open_for_changes(self) -> None:
        # The inbox was opened read-only, so that reading marks nothing.
        if not self._is_open_for_changes:
            self._command(
                "opening of the inbox", lambda: self._connection.select(INBOX, readonly=False)
            )
            self._is_open_for_changes = True

    def _folder_marked(self, marks: Sequence[str], purpose: str) -> str:
        """The quoted name of the folder that the server marks with one of the marks."""
        listed = self._command("list of folders", lambda: self._connection.list())
        for line in listed:
            if not isinstance(line, bytes):
                continue
            folder = _LISTED_FOLDER.fullmatch(line.decode("utf-8", "replace"))
            if folder and any(mark in folder["marks"].split() for mark in marks):
                return _quoted(folder["name"])
        raise MailboxError(f"the server names no {purpose} folder")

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


def _quoted(folder_name: str) -> str:
    """The folder name as IMAP wants it in a command. The list of folders may quote it already."""
    if folder_name.startswith('"') and folder_name.endswith('"') and len(folder_name) > 1:
        return folder_name
    return '"' + folder_name.replace("\\", "\\\\").replace('"', '\\"') + '"'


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

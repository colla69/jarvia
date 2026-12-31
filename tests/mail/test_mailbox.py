"""The IMAP mailbox, with a made-up connection in the place of the network."""

import imaplib
import ssl
from datetime import timedelta

import pytest

from jarvia.mail import mailbox as mailbox_module
from jarvia.mail.mailbox import (
    NETWORK_TIMEOUT_SECONDS,
    ImapMailbox,
    MailboxError,
    sign_in,
)
from jarvia.settings.mail import MailAccount
from mail.fakes import MADE_UP_PASSWORD, made_up_mail

PRIVATE = MailAccount("private", "someone@example.com")


class FakeImapConnection:
    """Answers like an IMAP server through imaplib, for the mails it holds."""

    def __init__(self, mails=None, unread_numbers=(), refuses_login=False):
        self.mails = mails or {}
        self.unread_numbers = list(unread_numbers)
        self.refuses_login = refuses_login
        self.commands = []
        self.literal = None
        self.selected = None
        self.is_logged_out = False

    def login(self, user, password):
        if self.refuses_login:
            raise imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] Invalid credentials (Failure)")
        return "OK", [b"Logged in"]

    def select(self, mailbox, readonly):
        self.selected = (mailbox, readonly)
        return "OK", [str(len(self.mails)).encode()]

    def uid(self, command, *arguments):
        self.commands.append((command, arguments, self.literal))
        self.literal = None
        if command == "SEARCH":
            numbers = self.unread_numbers if arguments == ("UNSEEN",) else list(self.mails)
            return "OK", [" ".join(map(str, numbers)).encode()]
        number_set, what = arguments
        data = []
        for number in map(int, number_set.split(",")):
            if number in self.mails:
                content = self.mails[number].as_bytes()
                data += [(f"1 (UID {number} BODY[] {{{len(content)}}}".encode(), content), b")"]
        return "OK", data or [None]

    def logout(self):
        self.is_logged_out = True
        return "BYE", [b""]


def test_the_unread_mails_come_newest_first_without_marking_them():
    connection = FakeImapConnection(
        mails={
            7: made_up_mail(subject="Older", age=timedelta(days=2)),
            9: made_up_mail(subject="Newer", age=timedelta(hours=1)),
            8: made_up_mail(subject="Read already"),
        },
        unread_numbers=[7, 9],
    )

    summaries = ImapMailbox(connection).unread_summaries(limit=20)

    assert [(summary.number, summary.subject) for summary in summaries] == [
        (9, "Newer"),
        (7, "Older"),
    ]
    assert summaries[0].sender_name == "Anna Example"
    fetch = connection.commands[-1]
    assert fetch[0] == "FETCH"
    assert "BODY.PEEK" in fetch[1][1]


def test_at_most_the_limit_of_the_newest_mails_is_fetched():
    mails = {number: made_up_mail(age=timedelta(minutes=100 - number)) for number in range(1, 31)}
    connection = FakeImapConnection(mails, unread_numbers=list(mails))

    summaries = ImapMailbox(connection).unread_summaries(limit=20)

    assert [summary.number for summary in summaries] == list(range(30, 10, -1))


def test_the_search_sends_the_words_as_they_are():
    connection = FakeImapConnection({3: made_up_mail(subject='Café "Roma"')})

    summaries = ImapMailbox(connection).matching_summaries('Café "Roma"', limit=20)

    assert connection.commands[0] == (
        "SEARCH",
        ("CHARSET", "UTF-8", "TEXT"),
        'Café "Roma"'.encode(),
    )
    assert [summary.subject for summary in summaries] == ['Café "Roma"']


def test_reading_a_mail_does_not_mark_it_as_read():
    connection = FakeImapConnection({4821: made_up_mail(subject="Lunch")})

    message = ImapMailbox(connection).message(4821)

    assert message["Subject"] == "Lunch"
    assert connection.commands == [("FETCH", ("4821", "(BODY.PEEK[])"), None)]


def test_a_missing_mail_is_none():
    assert ImapMailbox(FakeImapConnection()).message(1) is None


def test_a_failed_command_is_a_mailbox_error():
    connection = FakeImapConnection()
    connection.uid = lambda *arguments: ("NO", [b"Made-up server trouble"])

    with pytest.raises(MailboxError, match="Made-up server trouble"):
        ImapMailbox(connection).unread_summaries(limit=20)


@pytest.fixture
def opened_connections(monkeypatch):
    """Records how `sign_in` connects, and hands out a made-up connection."""
    opened = []

    def open_connection(host, port, *, ssl_context, timeout):
        opened.append((host, port, ssl_context, timeout))
        return opened_connections.connection

    opened_connections = type("Opened", (), {"connection": FakeImapConnection(), "calls": opened})
    monkeypatch.setattr(mailbox_module.imaplib, "IMAP4_SSL", open_connection)
    return opened_connections


def test_signing_in_uses_tls_a_timeout_and_a_read_only_inbox(opened_connections):
    sign_in(PRIVATE, MADE_UP_PASSWORD)

    [(host, port, ssl_context, timeout)] = opened_connections.calls
    assert (host, port, timeout) == ("imap.gmail.com", 993, NETWORK_TIMEOUT_SECONDS)
    assert isinstance(ssl_context, ssl.SSLContext)
    assert ssl_context.verify_mode == ssl.CERT_REQUIRED
    assert opened_connections.connection.selected == ("INBOX", True)


def test_a_failed_sign_in_gives_the_reason_but_never_the_password(opened_connections):
    opened_connections.connection = FakeImapConnection(refuses_login=True)

    with pytest.raises(MailboxError) as raised:
        sign_in(PRIVATE, MADE_UP_PASSWORD)

    assert "Invalid credentials" in str(raised.value)
    assert MADE_UP_PASSWORD not in str(raised.value)
    assert opened_connections.connection.is_logged_out


def test_a_server_that_repeats_the_password_does_not_show_it(opened_connections):
    connection = FakeImapConnection()

    def login(user, password):
        raise imaplib.IMAP4.error(f"bad password {password}".encode())

    connection.login = login
    opened_connections.connection = connection

    with pytest.raises(MailboxError) as raised:
        sign_in(PRIVATE, MADE_UP_PASSWORD)

    assert MADE_UP_PASSWORD not in str(raised.value)


def test_an_unreachable_server_is_a_mailbox_error(monkeypatch):
    def refuse(*arguments, **options):
        raise TimeoutError("timed out")

    monkeypatch.setattr(mailbox_module.imaplib, "IMAP4_SSL", refuse)

    with pytest.raises(MailboxError, match="imap.gmail.com cannot be reached: timed out"):
        sign_in(PRIVATE, MADE_UP_PASSWORD)

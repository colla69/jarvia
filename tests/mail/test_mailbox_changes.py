"""The changes to one mail over IMAP, with a made-up connection in the place of the network."""

import pytest

from jarvia.mail.mailbox import ImapMailbox, MailboxError
from mail.fakes import made_up_mail

GMAIL_FOLDERS = [
    b'(\\HasNoChildren) "/" "INBOX"',
    b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"',
    b'(\\HasNoChildren \\Sent) "/" "[Gmail]/Sent Mail"',
    b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Trash"',
]


class FakeImapConnection:
    def __init__(self, folders=GMAIL_FOLDERS, mail_numbers=(4821,)):
        self.folders = list(folders)
        self.mail_numbers = list(mail_numbers)
        self.commands = []
        self.selected = []
        self.appended = []

    def select(self, mailbox, readonly):
        self.selected.append((mailbox, readonly))
        return "OK", [b"1"]

    def list(self):
        return "OK", self.folders

    def uid(self, command, *arguments):
        self.commands.append((command, *arguments))
        if command == "SEARCH":
            found = [number for number in self.mail_numbers if str(number) == arguments[1]]
            return "OK", [" ".join(map(str, found)).encode()]
        return "OK", [b""]

    def append(self, mailbox, flags, date_time, message):
        self.appended.append((mailbox, flags, message))
        return "OK", [b"APPEND completed"]


def test_archive_moves_the_mail_to_the_folder_of_all_mail():
    connection = FakeImapConnection()

    ImapMailbox(connection).archive(4821)

    assert connection.selected == [("INBOX", False)]
    assert connection.commands == [("MOVE", "4821", '"[Gmail]/All Mail"')]


def test_trash_moves_the_mail_to_the_trash_and_deletes_nothing():
    connection = FakeImapConnection()

    ImapMailbox(connection).trash(4821)

    assert connection.commands == [("MOVE", "4821", '"[Gmail]/Trash"')]
    for command in connection.commands:
        assert "EXPUNGE" not in command
        assert "\\Deleted" not in " ".join(command)


def test_an_unquoted_folder_name_gets_quoted():
    connection = FakeImapConnection(folders=[b'(\\HasNoChildren \\Archive) "." Archive'])

    ImapMailbox(connection).archive(4821)

    assert connection.commands == [("MOVE", "4821", '"Archive"')]


def test_a_server_without_a_trash_folder_says_so():
    connection = FakeImapConnection(folders=[b'(\\HasNoChildren) "/" "INBOX"'])

    with pytest.raises(MailboxError, match="no trash folder"):
        ImapMailbox(connection).trash(4821)

    assert connection.commands == []


def test_marking_changes_the_seen_mark_of_one_mail():
    connection = FakeImapConnection()
    mailbox = ImapMailbox(connection)

    mailbox.mark_read(4821)
    mailbox.mark_unread(4821)

    assert connection.commands == [
        ("STORE", "4821", "+FLAGS", "(\\Seen)"),
        ("STORE", "4821", "-FLAGS", "(\\Seen)"),
    ]
    # The inbox is opened for changes once.
    assert connection.selected == [("INBOX", False)]


def test_the_mailbox_knows_whether_it_has_a_mail():
    mailbox = ImapMailbox(FakeImapConnection())

    assert mailbox.has_message(4821)
    assert not mailbox.has_message(1)


def test_a_sent_mail_goes_into_the_sent_folder_as_read():
    connection = FakeImapConnection()

    ImapMailbox(connection).save_sent(made_up_mail(subject="Made-up answer"))

    folder, flags, message = connection.appended[0]
    assert (folder, flags) == ('"[Gmail]/Sent Mail"', "(\\Seen)")
    assert b"Made-up answer" in message

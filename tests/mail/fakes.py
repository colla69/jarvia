"""Stand-ins for the keyring and the mail server, and made-up mails, so no test needs either."""

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

import keyring.backend
import keyring.errors

from jarvia.mail.mailbox import MailboxError, MailSummary, sender_name, sent_at

MADE_UP_PASSWORD = "made-up-app-password-1234"


class FakeKeyring(keyring.backend.KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.passwords = {}

    def get_password(self, service, username):
        return self.passwords.get((service, username))

    def set_password(self, service, username, password):
        self.passwords[(service, username)] = password

    def delete_password(self, service, username):
        if (service, username) not in self.passwords:
            raise keyring.errors.PasswordDeleteError(username)
        del self.passwords[(service, username)]


class FakeMailbox:
    """An inbox in memory: mails by number, and the numbers of the unread ones."""

    def __init__(self, mails=None, unread_numbers=()):
        self.mails = dict(mails or {})
        self.unread_numbers = set(unread_numbers)
        self.searched_words = []
        self.archived = []
        self.trashed = []
        self.sent_folder = []
        self.is_closed = False

    def unread_summaries(self, limit):
        return self._summaries(self.unread_numbers, limit)

    def matching_summaries(self, words, limit):
        self.searched_words.append(words)
        numbers = [
            number
            for number, mail in self.mails.items()
            if words.casefold() in str(mail).casefold()
        ]
        return self._summaries(numbers, limit)

    def message(self, number):
        return self.mails.get(number)

    def has_message(self, number):
        return number in self.mails

    def archive(self, number):
        self.archived.append(self.mails.pop(number))

    def trash(self, number):
        self.trashed.append(self.mails.pop(number))

    def mark_read(self, number):
        self.unread_numbers.discard(number)

    def mark_unread(self, number):
        self.unread_numbers.add(number)

    def save_sent(self, message):
        self.sent_folder.append(message)

    def close(self):
        self.is_closed = True

    def _summaries(self, numbers, limit):
        summaries = [
            MailSummary(
                number,
                sender_name(self.mails[number]),
                str(self.mails[number]["Subject"]),
                sent_at(self.mails[number]),
            )
            for number in sorted(numbers)[-limit:]
        ]
        return sorted(summaries, key=lambda summary: summary.sent_at, reverse=True)


class FakeMailServer:
    """Hands out a fake mailbox per address, and refuses a wrong password."""

    def __init__(self):
        self.mailboxes = {}
        self.passwords = {}
        self.sign_ins = []

    def add_mailbox(self, address, password, mailbox):
        self.mailboxes[address] = mailbox
        self.passwords[address] = password

    def sign_in(self, account, password):
        self.sign_ins.append(account.address)
        if self.passwords.get(account.address) != password:
            raise MailboxError("[AUTHENTICATIONFAILED] Invalid credentials (Failure)")
        return self.mailboxes[account.address]


class FakeOutbox:
    """An SMTP server in memory: keeps the mails that were sent, and who signed in."""

    def __init__(self):
        self.sent = []
        self.sign_ins = []
        self.is_closed = False

    def sign_in(self, account, password):
        self.sign_ins.append((account.address, account.smtp_host, password))
        return self

    def send(self, message):
        self.sent.append(message)

    def close(self):
        self.is_closed = True


def made_up_mail(
    subject="Lunch on Friday",
    sender="Anna Example <anna@example.com>",
    text="Shall we have lunch on Friday?\n",
    html=None,
    age=timedelta(hours=2, minutes=1),
    attachments=(),
    headers=(),
):
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "someone@example.com"
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime.now(UTC) - age)
    for name, value in headers:
        message[name] = value
    message.set_content(text)
    if html is not None:
        message.add_alternative(html, subtype="html")
    for name in attachments:
        message.add_attachment(
            b"made-up content", maintype="application", subtype="pdf", filename=name
        )
    return message

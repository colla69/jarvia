"""Sends mail of one account over SMTP with TLS."""

import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from jarvia.settings.mail import MailAccount

SMTP_TLS_PORT = 465
NETWORK_TIMEOUT_SECONDS = 20


class OutboxError(Exception):
    """The mail cannot be sent. The message never holds a password."""


class Outbox(Protocol):
    def send(self, message: EmailMessage) -> None:
        """Send the mail to the addresses in its headers. Raise `OutboxError` if that fails."""
        ...

    def close(self) -> None: ...


def sign_in_to_send(account: MailAccount, password: str) -> "SmtpOutbox":
    """Sign in to the account's SMTP server over TLS. Raise `OutboxError` if that fails."""
    try:
        connection = smtplib.SMTP_SSL(
            account.smtp_host,
            SMTP_TLS_PORT,
            context=ssl.create_default_context(),
            timeout=NETWORK_TIMEOUT_SECONDS,
        )
    except OSError as error:
        raise OutboxError(f"{account.smtp_host} cannot be reached: {error}") from None
    try:
        connection.login(account.address, password)
    except (OSError, smtplib.SMTPException) as error:
        _quit_quietly(connection)
        reason = str(error)
        # A server could repeat what it got. Never let the password reach an output.
        raise OutboxError(reason.replace(password, "***") if password else reason) from None
    return SmtpOutbox(connection)


class SmtpOutbox:
    def __init__(self, connection: smtplib.SMTP) -> None:
        self._connection = connection

    def send(self, message: EmailMessage) -> None:
        try:
            refused = self._connection.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise OutboxError(f"the server did not take the mail: {error}") from None
        if refused:
            raise OutboxError(f"the server refused {', '.join(refused)}")

    def close(self) -> None:
        _quit_quietly(self._connection)


def _quit_quietly(connection: smtplib.SMTP) -> None:
    try:
        connection.quit()
    except (OSError, smtplib.SMTPException):
        # The connection is gone anyway.
        return

"""The mail accounts: their passwords in the keyring, and their sections in the settings file.

The password of an account lives only in the keyring of the system, such as the Keychain on
macOS or the Secret Service on Linux. It never goes into a file, a setting or an output.
"""

import json
import tomllib
from pathlib import Path

import keyring
import keyring.errors

from jarvia.settings import mail as mail_settings
from jarvia.settings._checks import ConfigError
from jarvia.settings.mail import MailAccount

KEYRING_SERVICE = "jarvia-mail"
# The IMAP server that the owner checked the password with, beside the password. The helper can
# write a settings file of its own and point Jarvia at it, so a server named only in the
# settings could be one that collects passwords.
KEYRING_HOST_SERVICE = "jarvia-mail-host"
# The same for the SMTP server that sends. An account added before Jarvia could send has none.
KEYRING_SMTP_HOST_SERVICE = "jarvia-mail-smtp-host"


class AccountError(Exception):
    """The account cannot be added, removed or used. The message never holds a password."""


def stored_password(account: MailAccount) -> str:
    """The password of the account, if the keyring holds it for the account's IMAP server."""
    password = _keyring_entry(KEYRING_SERVICE, account.address)
    stored_host = _keyring_entry(KEYRING_HOST_SERVICE, account.address)
    if password is None or stored_host is None:
        raise AccountError(
            f"The keyring holds no password for {account.address}. "
            "Add the account again in a terminal with `jarvia mail add`."
        )
    if stored_host != account.imap_host:
        raise AccountError(
            f"The settings name the server {account.imap_host} for {account.name}, but the "
            f"password is for {stored_host}. Add the account again in a terminal if that is right."
        )
    return password


def password_for_sending(account: MailAccount) -> str:
    """The password of the account, if the keyring holds it for both of its servers."""
    password = stored_password(account)
    stored_smtp_host = _keyring_entry(KEYRING_SMTP_HOST_SERVICE, account.address)
    if stored_smtp_host is None:
        # Added before Jarvia could send: only the default pair of servers is known to be right.
        is_right_host = (account.imap_host, account.smtp_host) == (
            mail_settings.DEFAULT_IMAP_HOST,
            mail_settings.DEFAULT_SMTP_HOST,
        )
    else:
        is_right_host = stored_smtp_host == account.smtp_host
    if not is_right_host:
        raise AccountError(
            f"The settings name the server {account.smtp_host} for sending from {account.name}, "
            "but the password is not for it. If that is right, add the account again."
        )
    return password


def store_password(account: MailAccount, password: str) -> None:
    try:
        keyring.set_password(KEYRING_SERVICE, account.address, password)
        keyring.set_password(KEYRING_HOST_SERVICE, account.address, account.imap_host)
        keyring.set_password(KEYRING_SMTP_HOST_SERVICE, account.address, account.smtp_host)
    except keyring.errors.KeyringError as error:
        raise AccountError(f"The keyring cannot store the password: {error}") from None


def forget_password(address: str) -> None:
    for service in (KEYRING_SERVICE, KEYRING_HOST_SERVICE, KEYRING_SMTP_HOST_SERVICE):
        try:
            keyring.delete_password(service, address)
        except keyring.errors.PasswordDeleteError:
            # The entry was gone already, which is what the owner wants.
            continue
        except keyring.errors.KeyringError as error:
            raise AccountError(f"The keyring cannot remove the password: {error}") from None


def _keyring_entry(service: str, address: str) -> str | None:
    try:
        return keyring.get_password(service, address)
    except keyring.errors.KeyringError as error:
        raise AccountError(f"The keyring cannot be read: {error}") from None


def settings_with_account(settings_text: str, account: MailAccount) -> str:
    """The text of the settings file with a new section for the account at its end.

    Raise `AccountError` if the new text would not be valid settings.
    """
    section = f"\n[mail.accounts.{account.name}]\naddress = {json.dumps(account.address)}\n"
    if account.imap_host != mail_settings.DEFAULT_IMAP_HOST:
        section += f"imap_host = {json.dumps(account.imap_host)}\n"
    if account.smtp_host != mail_settings.DEFAULT_SMTP_HOST:
        section += f"smtp_host = {json.dumps(account.smtp_host)}\n"
    separator = "" if settings_text.endswith("\n") or not settings_text else "\n"
    new_text = settings_text + separator + section
    if not _is_usable(new_text):
        raise AccountError(
            "The account cannot be written into the settings, because they hold the mail "
            "accounts in another form. Write the section by hand:" + section
        )
    return new_text


def settings_without_account(settings_text: str, name: str) -> str:
    """The text of the settings file without the section of the account.

    Raise `AccountError` if the section is not where `jarvia mail add` writes it, or if any
    other setting would change.
    """
    header = f"[mail.accounts.{name}]"
    kept_lines = []
    is_in_section = False
    for line in settings_text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("["):
            is_in_section = stripped == header
            if is_in_section:
                continue
        # Comments of the owner stay, since the last ones can be about the next section.
        if not is_in_section or not stripped or stripped.startswith("#"):
            kept_lines.append(line)
    new_text = "".join(kept_lines)
    if not _differs_only_by_account(settings_text, new_text, name):
        raise AccountError(
            f"The settings hold the account {name} in another form. Remove it there by hand."
        )
    return new_text


def _differs_only_by_account(old_text: str, new_text: str, name: str) -> bool:
    """Whether the new settings are the old ones with exactly this account taken out."""
    try:
        old_tables = tomllib.loads(old_text)
        new_tables = tomllib.loads(new_text)
    except tomllib.TOMLDecodeError:
        return False
    # The sections around the account can disappear together with the last account.
    for tables in (old_tables, new_tables):
        tables.setdefault(mail_settings.SECTION, {}).setdefault("accounts", {})
    old_tables[mail_settings.SECTION]["accounts"].pop(name, None)
    return new_tables == old_tables


def read_settings_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except OSError as error:
        raise AccountError(f"{path} cannot be read: {error.strerror}") from error


def write_settings_text(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise AccountError(f"{path} cannot be written: {error.strerror}") from error


def _is_usable(settings_text: str) -> bool:
    """Whether the text is valid TOML with valid settings for mail."""
    try:
        mail_settings.from_table(tomllib.loads(settings_text).get(mail_settings.SECTION, {}))
    except (tomllib.TOMLDecodeError, ConfigError, AttributeError):
        return False
    return True

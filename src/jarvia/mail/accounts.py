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


class AccountError(Exception):
    """The account cannot be added, removed or used. The message never holds a password."""


def stored_password(address: str) -> str:
    try:
        password = keyring.get_password(KEYRING_SERVICE, address)
    except keyring.errors.KeyringError as error:
        raise AccountError(f"The keyring cannot be read: {error}") from None
    if password is None:
        raise AccountError(
            f"The keyring holds no password for {address}. "
            "Add the account again in a terminal with `jarvia mail add`."
        )
    return password


def store_password(address: str, password: str) -> None:
    try:
        keyring.set_password(KEYRING_SERVICE, address, password)
    except keyring.errors.KeyringError as error:
        raise AccountError(f"The keyring cannot store the password: {error}") from None


def forget_password(address: str) -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, address)
    except keyring.errors.PasswordDeleteError:
        # The password was gone already, which is what the owner wants.
        return
    except keyring.errors.KeyringError as error:
        raise AccountError(f"The keyring cannot remove the password: {error}") from None


def settings_with_account(settings_text: str, account: MailAccount) -> str:
    """The text of the settings file with a new section for the account at its end.

    Raise `AccountError` if the new text would not be valid settings.
    """
    section = f"\n[mail.accounts.{account.name}]\naddress = {json.dumps(account.address)}\n"
    if account.imap_host != mail_settings.DEFAULT_IMAP_HOST:
        section += f"imap_host = {json.dumps(account.imap_host)}\n"
    separator = "" if settings_text.endswith("\n") or not settings_text else "\n"
    new_text = settings_text + separator + section
    if _account_names(new_text) is None:
        raise AccountError(
            "The account cannot be written into the settings, because they hold the mail "
            "accounts in another form. Write the section by hand:" + section
        )
    return new_text


def settings_without_account(settings_text: str, name: str) -> str:
    """The text of the settings file without the section of the account.

    Raise `AccountError` if the section is not where `jarvia mail add` writes it.
    """
    header = f"[mail.accounts.{name}]"
    kept_lines = []
    is_in_section = False
    for line in settings_text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("["):
            is_in_section = stripped == header
        if not is_in_section:
            kept_lines.append(line)
    new_text = "".join(kept_lines)
    names = _account_names(new_text)
    if names is None or name in names:
        raise AccountError(
            f"The settings hold the account {name} in another form. Remove it there by hand."
        )
    return new_text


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


def _account_names(settings_text: str) -> set[str] | None:
    """The names of the accounts in the text, or None if it is not valid settings for mail."""
    try:
        table = tomllib.loads(settings_text).get(mail_settings.SECTION, {})
        config = mail_settings.from_table(table)
    except (tomllib.TOMLDecodeError, ConfigError, AttributeError):
        return None
    return {account.name for account in config.accounts}

"""The `[mail]` section: the mail accounts that Jarvia reads. No password is ever in here."""

import re
from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, non_empty_text, reject_unknown_keys

SECTION = "mail"
EXAMPLE = """\
[mail]
# The mail accounts. Add one in a terminal with `jarvia mail add <name> <address>`.
accounts = {}
"""

DEFAULT_IMAP_HOST = "imap.gmail.com"
DEFAULT_SMTP_HOST = "smtp.gmail.com"

# The name is the word the owner says, and it is the first part of each mail id.
ACCOUNT_NAME_PATTERN = re.compile(r"[a-z0-9_]+")
_ADDRESS_PATTERN = re.compile(r"[^\s@\"\\]+@[^\s@\"\\]+\.[^\s@\"\\]+")
_HOST_PATTERN = re.compile(r"[A-Za-z0-9.-]+")


@dataclass(frozen=True)
class MailAccount:
    name: str
    address: str
    imap_host: str = DEFAULT_IMAP_HOST
    smtp_host: str = DEFAULT_SMTP_HOST


@dataclass(frozen=True)
class MailConfig:
    accounts: tuple[MailAccount, ...]

    def account_named(self, name: str) -> MailAccount | None:
        return next((account for account in self.accounts if account.name == name), None)


def from_table(table: dict) -> MailConfig:
    reject_unknown_keys(table, known_keys={"accounts"}, prefix="mail.")
    accounts_table = table.get("accounts", {})
    if not isinstance(accounts_table, dict):
        raise ConfigError("mail.accounts must hold sections, written as [mail.accounts.name]")
    return MailConfig(tuple(_account(name, setting) for name, setting in accounts_table.items()))


def is_valid_account_name(name: str) -> bool:
    return ACCOUNT_NAME_PATTERN.fullmatch(name) is not None


def is_valid_address(address: str) -> bool:
    return _ADDRESS_PATTERN.fullmatch(address) is not None


def is_valid_host(host: str) -> bool:
    return _HOST_PATTERN.fullmatch(host) is not None


def _account(name: str, table: object) -> MailAccount:
    prefix = f"mail.accounts.{name}"
    if not is_valid_account_name(name):
        raise ConfigError(
            f"{prefix}: an account name has only small letters, digits and underscores"
        )
    if not isinstance(table, dict):
        raise ConfigError(f"{prefix} must be a section, written as [{prefix}]")
    known_keys = {"address", "imap_host", "smtp_host"}
    reject_unknown_keys(table, known_keys, prefix=f"{prefix}.")
    if "address" not in table:
        raise ConfigError(f"{prefix}.address is missing")
    address = non_empty_text(table["address"], key=f"{prefix}.address")
    if not is_valid_address(address):
        raise ConfigError(f"{prefix}.address must be a mail address such as someone@example.com")
    return MailAccount(
        name=name,
        address=address,
        imap_host=_host(table.get("imap_host", DEFAULT_IMAP_HOST), f"{prefix}.imap_host"),
        smtp_host=_host(table.get("smtp_host", DEFAULT_SMTP_HOST), f"{prefix}.smtp_host"),
    )


def _host(setting: object, key: str) -> str:
    host = non_empty_text(setting, key)
    if not is_valid_host(host):
        raise ConfigError(f"{key} must be a host name such as imap.example.com")
    return host

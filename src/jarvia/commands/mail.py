"""`jarvia mail`: sets up mail accounts, and lists and reads the mails in their inboxes.

`add` and `remove` are for the owner at a terminal. The others only read, and they never mark
a mail as read.
"""

import argparse
import getpass
import re
import sys
from datetime import UTC, datetime

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._start import load_settings
from jarvia.config import ConfigError, default_config_path
from jarvia.helper import HelperError
from jarvia.mail.accounts import (
    AccountError,
    forget_password,
    read_settings_text,
    settings_with_account,
    settings_without_account,
    store_password,
    stored_password,
    write_settings_text,
)
from jarvia.mail.mailbox import Mailbox, MailboxError, MailSummary, sender_name, sent_at, sign_in
from jarvia.mail.message_text import age_in_words, mail_text
from jarvia.settings.mail import (
    DEFAULT_IMAP_HOST,
    MailAccount,
    MailConfig,
    is_valid_account_name,
    is_valid_address,
    is_valid_host,
)

EXIT_MAIL_ERROR = 1
LONGEST_LIST = 20

NO_ACCOUNT_LINE = (
    "No mail account is set up. The owner sets one up in a terminal with "
    "`jarvia mail add <name> <address>`. The steps are in docs/features/mail.md of Jarvia."
)
NO_TERMINAL_LINE = "Run `jarvia mail add` in a terminal, where you can type the password."

_MAIL_ID = re.compile(r"(?P<account>[a-z0-9_]+)-(?P<number>\d+)")

# A test puts a fake mailbox here, so no test signs in anywhere.
open_mailbox = sign_in


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("mail", help="set up mail accounts and read their mails")
    # No --config: a settings file that the helper wrote could send the owner's password from
    # the keyring to a server that it chose.
    actions = parser.add_subparsers(dest="action", title="actions")
    adding = actions.add_parser("add", help="add a mail account; asks for its app password")
    adding.add_argument("name", help="the name that you say for the account, such as private")
    adding.add_argument("address", help="the mail address of the account")
    adding.add_argument(
        "--imap-host",
        default=DEFAULT_IMAP_HOST,
        metavar="HOST",
        help=f"the IMAP server of the provider (default: {DEFAULT_IMAP_HOST})",
    )
    removing = actions.add_parser("remove", help="remove a mail account and its password")
    removing.add_argument("name", help="the name of the account")
    actions.add_parser("accounts", help="name the mail accounts")
    unread = actions.add_parser("unread", help="list the unread mails of the inboxes")
    unread.add_argument("--account", metavar="NAME", help="only this account")
    search = actions.add_parser("search", help="list the mails of the inboxes with these words")
    search.add_argument("words", nargs="+", help="the words to look for")
    search.add_argument("--account", metavar="NAME", help="only this account")
    reading = actions.add_parser("read", help="show one mail, without marking it as read")
    reading.add_argument("id", help="the id of the mail, such as private-4821")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one mail action and print what it found."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    try:
        output, all_went_well = _ACTIONS[arguments.action](arguments)
    except (ConfigError, HelperError, AccountError, MailboxError) as error:
        print(error, file=sys.stderr)
        return EXIT_MAIL_ERROR
    print(output)
    return EXIT_OK if all_went_well else EXIT_MAIL_ERROR


def _add(arguments: argparse.Namespace) -> tuple[str, bool]:
    if not sys.stdin.isatty():
        raise AccountError(NO_TERMINAL_LINE)
    account = MailAccount(arguments.name, arguments.address, imap_host=arguments.imap_host)
    if not is_valid_account_name(account.name):
        raise AccountError("An account name has only small letters, digits and underscores.")
    if not is_valid_address(account.address):
        raise AccountError(f"{account.address} is not a mail address.")
    if not is_valid_host(account.imap_host):
        raise AccountError(f"{account.imap_host} is not a host name.")
    if _mail_config().account_named(account.name) is not None:
        raise AccountError(f"There is an account {account.name} already. Remove it first.")
    config_path = default_config_path()
    # Checked before the password is asked for, so a problem here costs the owner no typing.
    new_settings = settings_with_account(read_settings_text(config_path), account)
    password = getpass.getpass(f"The app password for {account.address}: ").strip()
    if not password:
        raise AccountError("No password was typed, so nothing changed.")
    _signed_in_mailbox(account, password).close()
    store_password(account, password)
    write_settings_text(config_path, new_settings)
    return f"Added the account {account.name} ({account.address}).", True


def _remove(arguments: argparse.Namespace) -> tuple[str, bool]:
    config = _mail_config()
    account = _account_named(config, arguments.name)
    config_path = default_config_path()
    write_settings_text(
        config_path, settings_without_account(read_settings_text(config_path), account.name)
    )
    if not any(other.address == account.address for other in config.accounts if other != account):
        forget_password(account.address)
    return f"Removed the account {account.name} ({account.address}).", True


def _accounts(arguments: argparse.Namespace) -> tuple[str, bool]:
    accounts = _mail_config().accounts
    if not accounts:
        return NO_ACCOUNT_LINE, True
    return "\n".join(f"{account.name}: {account.address}" for account in accounts), True


def _unread(arguments: argparse.Namespace) -> tuple[str, bool]:
    return _listed_mails(
        arguments.account,
        lambda mailbox: mailbox.unread_summaries(LONGEST_LIST),
        nothing_found="No unread mail.",
        most_lines=None,
    )


def _search(arguments: argparse.Namespace) -> tuple[str, bool]:
    words = " ".join(arguments.words)
    return _listed_mails(
        arguments.account,
        lambda mailbox: mailbox.matching_summaries(words, LONGEST_LIST),
        nothing_found=f"No mail holds {words}.",
        most_lines=LONGEST_LIST,
    )


def _read(arguments: argparse.Namespace) -> tuple[str, bool]:
    mail_id = _MAIL_ID.fullmatch(arguments.id)
    if mail_id is None:
        raise AccountError(f"{arguments.id} is not a mail id. An id looks like private-4821.")
    account = _account_named(_mail_config(), mail_id["account"])
    mailbox = _opened_mailbox(account)
    try:
        message = _from_mailbox(account, lambda: mailbox.message(int(mail_id["number"])))
    finally:
        mailbox.close()
    if message is None:
        raise AccountError(f"The inbox of {account.name} has no mail {arguments.id}.")
    age = age_in_words(sent_at(message), datetime.now(UTC))
    sender = _one_line(str(message.get("From", ""))) or sender_name(message)
    return (
        f"From: {sender}\n"
        f"Date: {_one_line(str(message.get('Date', '')))} ({age})\n"
        f"Subject: {_one_line(str(message.get('Subject', ''))) or '(no subject)'}\n"
        f"\n{mail_text(message)}"
    ), True


def _listed_mails(
    account_name: str | None, find, nothing_found: str, most_lines: int | None
) -> tuple[str, bool]:
    """The lines of the mails that `find` gives for each account, newest first.

    `most_lines` limits the mails of all accounts together. None means no limit.
    """
    config = _mail_config()
    if not config.accounts:
        return NO_ACCOUNT_LINE, True
    accounts = config.accounts if account_name is None else [_account_named(config, account_name)]
    found: list[tuple[MailAccount, MailSummary]] = []
    problems: list[str] = []
    for account in accounts:
        try:
            summaries = _summaries_of(account, find)
        except (AccountError, MailboxError) as error:
            problems.append(str(error))
            continue
        found += [(account, summary) for summary in summaries]
    found.sort(key=lambda pair: pair[1].sent_at, reverse=True)
    now = datetime.now(UTC)
    lines = [_mail_line(account, summary, now) for account, summary in found[:most_lines]]
    if not lines and not problems:
        lines = [nothing_found]
    return "\n".join(lines + problems), not problems


def _summaries_of(account: MailAccount, find) -> list[MailSummary]:
    mailbox = _opened_mailbox(account)
    try:
        return _from_mailbox(account, lambda: find(mailbox))
    finally:
        mailbox.close()


def _mail_line(account: MailAccount, summary: MailSummary, now: datetime) -> str:
    return " | ".join(
        [
            f"{account.name}-{summary.number}",
            account.name,
            _one_line(summary.sender_name),
            _one_line(summary.subject),
            age_in_words(summary.sent_at, now),
        ]
    )


def _opened_mailbox(account: MailAccount) -> Mailbox:
    return _signed_in_mailbox(account, stored_password(account))


def _signed_in_mailbox(account: MailAccount, password: str) -> Mailbox:
    try:
        return open_mailbox(account, password)
    except MailboxError as error:
        problem = f"Cannot sign in to {account.name} ({account.address}): {error}"
        raise MailboxError(problem) from None


def _from_mailbox(account: MailAccount, read):
    try:
        return read()
    except MailboxError as error:
        raise MailboxError(f"The mail of {account.name} cannot be read: {error}") from None


def _mail_config() -> MailConfig:
    return load_settings().section(MailConfig)


def _account_named(config: MailConfig, name: str) -> MailAccount:
    account = config.account_named(name)
    if account is None:
        known = ", ".join(account.name for account in config.accounts) or "none"
        raise AccountError(f"There is no mail account {name}. The accounts: {known}.")
    return account


def _one_line(text: str) -> str:
    return " ".join(text.split())


_ACTIONS = {
    "add": _add,
    "remove": _remove,
    "accounts": _accounts,
    "unread": _unread,
    "search": _search,
    "read": _read,
}

"""`jarvia mail`: sets up mail accounts, reads their inboxes, drafts and sends mail, and files it.

`add` asks the owner for the password at a terminal, or else in a small window of Jarvia. Reading never marks a mail as read. Each
change touches one mail, and `send` sends only a stored draft, unchanged.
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
from jarvia.helper import HelperError, helper_folder
from jarvia.mail.accounts import (
    AccountError,
    forget_password,
    password_for_sending,
    read_settings_text,
    settings_with_account,
    settings_without_account,
    store_password,
    stored_password,
    write_settings_text,
)
from jarvia.mail.drafts import (
    DRAFTS_FOLDER_NAME,
    DraftError,
    DraftFolder,
    new_draft,
    reply_draft,
)
from jarvia.mail.mailbox import Mailbox, MailboxError, MailSummary, sender_name, sent_at, sign_in
from jarvia.mail.message_text import age_in_words, mail_text
from jarvia.mail.password_box import NoDesktopError, ask_for_password
from jarvia.mail.outbox import Outbox, OutboxError, sign_in_to_send
from jarvia.settings.mail import (
    DEFAULT_IMAP_HOST,
    DEFAULT_SMTP_HOST,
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
NO_TERMINAL_OR_DESKTOP_LINE = (
    "jarvia mail add needs a terminal or a desktop, because you type the password yourself."
)

_MAIL_ID = re.compile(r"(?P<account>[a-z0-9_]+)-(?P<number>\d+)")

# These SMTP servers put a copy of each sent mail into the sent folder themselves. A second copy
# from Jarvia would show the mail twice.
SERVERS_THAT_KEEP_SENT_MAIL = frozenset({"smtp.gmail.com"})

# The actions that change one mail, and their help. One call never changes several mails.
_MAIL_CHANGES = {
    "archive": "move one mail out of the inbox into the archive",
    "trash": "move one mail into the trash; never deletes it for good",
    "mark-read": "mark one mail as read",
    "mark-unread": "mark one mail as unread",
}

# A test puts a fake mailbox and a fake outbox here, so no test signs in anywhere.
open_mailbox = sign_in
open_outbox = sign_in_to_send
# A test puts a fake window here, so no test opens one.
ask_in_a_box = ask_for_password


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
    adding.add_argument(
        "--smtp-host",
        default=DEFAULT_SMTP_HOST,
        metavar="HOST",
        help=f"the SMTP server of the provider, for sending (default: {DEFAULT_SMTP_HOST})",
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
    drafting = actions.add_parser("draft", help="store a draft of a mail; sends nothing")
    drafting.add_argument("--to", metavar="ADDRESS", help="the address of the new mail")
    drafting.add_argument("--subject", metavar="TEXT", help="the subject of the new mail")
    drafting.add_argument("--body", required=True, metavar="TEXT", help="the text of the mail")
    drafting.add_argument("--account", metavar="NAME", help="the account that sends it")
    drafting.add_argument(
        "--reply-to",
        metavar="ID",
        help="answer this mail: its sender, its subject and its thread",
    )
    sending = actions.add_parser("send", help="send a draft, unchanged, and remove it")
    sending.add_argument("draft_id", help="the id that `jarvia mail draft` printed")
    for action, description in _MAIL_CHANGES.items():
        changing = actions.add_parser(action, help=description)
        changing.add_argument("id", help="the id of one mail, such as private-4821")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one mail action and print what it found."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    try:
        output, all_went_well = _ACTIONS[arguments.action](arguments)
    except (ConfigError, HelperError, AccountError, MailboxError, DraftError, OutboxError) as error:
        print(error, file=sys.stderr)
        return EXIT_MAIL_ERROR
    print(output)
    return EXIT_OK if all_went_well else EXIT_MAIL_ERROR


def _add(arguments: argparse.Namespace) -> tuple[str, bool]:
    account = MailAccount(
        arguments.name,
        arguments.address,
        imap_host=arguments.imap_host,
        smtp_host=arguments.smtp_host,
    )
    if not is_valid_account_name(account.name):
        raise AccountError("An account name has only small letters, digits and underscores.")
    if not is_valid_address(account.address):
        raise AccountError(f"{account.address} is not a mail address.")
    for host in (account.imap_host, account.smtp_host):
        if not is_valid_host(host):
            raise AccountError(f"{host} is not a host name.")
    if _mail_config().account_named(account.name) is not None:
        raise AccountError(f"There is an account {account.name} already. Remove it first.")
    config_path = default_config_path()
    # Checked before the password is asked for, so a problem here costs the owner no typing.
    new_settings = settings_with_account(read_settings_text(config_path), account)
    password = _asked_password(account)
    if not password:
        raise AccountError("No password was typed, so nothing changed.")
    _signed_in_mailbox(account, password).close()
    store_password(account, password)
    write_settings_text(config_path, new_settings)
    return f"Added the account {account.name} ({account.address}).", True


def _asked_password(account: MailAccount) -> str:
    """The password from the owner: at the terminal, or else in the window of Jarvia.

    Never from an option, an environment variable or a pipe, where the helper could see it.
    """
    if sys.stdin.isatty():
        password = getpass.getpass(f"The app password for {account.address}: ")
    else:
        try:
            password = ask_in_a_box(account.address, account.imap_host, account.smtp_host)
        except NoDesktopError:
            raise AccountError(NO_TERMINAL_OR_DESKTOP_LINE) from None
        if password is None:
            return ""
    password = password.strip()
    if account.imap_host == DEFAULT_IMAP_HOST:
        # Google shows the 16 letters in four groups, and a paste takes the spaces along.
        password = "".join(password.split())
    return password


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
    account, number = _mail_of_id(_mail_config(), arguments.id)
    message = _with_mailbox(account, lambda mailbox: mailbox.message(number))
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


def _draft(arguments: argparse.Namespace) -> tuple[str, bool]:
    config = _mail_config()
    if arguments.reply_to is None:
        if arguments.to is None or arguments.subject is None:
            raise DraftError("A new mail needs --to and --subject. An answer needs --reply-to.")
        account = _sending_account(config, arguments.account)
        draft = new_draft(account.name, arguments.to, arguments.subject, arguments.body)
    else:
        if arguments.to is not None or arguments.subject is not None:
            raise DraftError(
                "An answer goes to the sender of the mail, with its subject. "
                "Leave out --to and --subject."
            )
        account, number = _mail_of_id(config, arguments.reply_to)
        if arguments.account not in (None, account.name):
            raise DraftError(f"The mail {arguments.reply_to} came to {account.name}.")
        original = _with_mailbox(account, lambda mailbox: mailbox.message(number))
        if original is None:
            raise AccountError(f"The inbox of {account.name} has no mail {arguments.reply_to}.")
        draft = reply_draft(account.name, original, arguments.body)
    draft_id = _draft_folder().store(draft)
    return f"Draft {draft_id} from {account.name}, not sent:\n{draft.text()}", True


def _send(arguments: argparse.Namespace) -> tuple[str, bool]:
    drafts = _draft_folder()
    draft = drafts.draft(arguments.draft_id)
    account = _account_named(_mail_config(), draft.account_name)
    message = draft.message(account)
    outbox = _signed_in_outbox(account, password_for_sending(account))
    try:
        _sent_from_outbox(account, lambda: outbox.send(message))
    finally:
        outbox.close()
    # Removed at once, so that the same draft can never go out twice.
    drafts.remove(arguments.draft_id)
    sent_line = f"Sent to {draft.to}."
    if account.smtp_host in SERVERS_THAT_KEEP_SENT_MAIL:
        return sent_line, True
    try:
        _with_mailbox(account, lambda mailbox: mailbox.save_sent(message))
    except (AccountError, MailboxError) as error:
        return f"{sent_line} No copy is in the sent folder: {error}", False
    return sent_line, True


def _archive(arguments: argparse.Namespace) -> tuple[str, bool]:
    _change_mail(arguments.id, lambda mailbox, number: mailbox.archive(number))
    return f"Archived {arguments.id}.", True


def _trash(arguments: argparse.Namespace) -> tuple[str, bool]:
    _change_mail(arguments.id, lambda mailbox, number: mailbox.trash(number))
    return f"Moved {arguments.id} to the trash.", True


def _mark_read(arguments: argparse.Namespace) -> tuple[str, bool]:
    _change_mail(arguments.id, lambda mailbox, number: mailbox.mark_read(number))
    return f"Marked {arguments.id} as read.", True


def _mark_unread(arguments: argparse.Namespace) -> tuple[str, bool]:
    _change_mail(arguments.id, lambda mailbox, number: mailbox.mark_unread(number))
    return f"Marked {arguments.id} as unread.", True


def _change_mail(mail_id: str, change) -> None:
    """Make one change to the one mail with this id, if the inbox has it."""
    account, number = _mail_of_id(_mail_config(), mail_id)

    def change_if_there(mailbox: Mailbox) -> None:
        if not mailbox.has_message(number):
            raise AccountError(f"The inbox of {account.name} has no mail {mail_id}.")
        change(mailbox, number)

    _with_mailbox(account, change_if_there)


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
            summaries = _with_mailbox(account, find)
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


def _with_mailbox(account: MailAccount, use):
    """What `use` gives for the signed-in mailbox of the account, which closes afterwards."""
    mailbox = _opened_mailbox(account)
    try:
        return _from_mailbox(account, lambda: use(mailbox))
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


def _signed_in_outbox(account: MailAccount, password: str) -> Outbox:
    try:
        return open_outbox(account, password)
    except OutboxError as error:
        problem = f"Cannot sign in to send from {account.name} ({account.address}): {error}"
        raise OutboxError(problem) from None


def _sent_from_outbox(account: MailAccount, send) -> None:
    try:
        send()
    except OutboxError as error:
        raise OutboxError(f"The mail from {account.name} was not sent: {error}") from None


def _draft_folder() -> DraftFolder:
    return DraftFolder(helper_folder() / DRAFTS_FOLDER_NAME)


def _mail_of_id(config: MailConfig, mail_id_text: str) -> tuple[MailAccount, int]:
    """The account and the number in the inbox of a mail id such as private-4821."""
    mail_id = _MAIL_ID.fullmatch(mail_id_text)
    if mail_id is None:
        raise AccountError(f"{mail_id_text} is not a mail id. An id looks like private-4821.")
    return _account_named(config, mail_id["account"]), int(mail_id["number"])


def _sending_account(config: MailConfig, account_name: str | None) -> MailAccount:
    if account_name is not None:
        return _account_named(config, account_name)
    if not config.accounts:
        raise AccountError(NO_ACCOUNT_LINE)
    if len(config.accounts) > 1:
        known = ", ".join(account.name for account in config.accounts)
        raise AccountError(f"Name the account that sends with --account. The accounts: {known}.")
    return config.accounts[0]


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
    "draft": _draft,
    "send": _send,
    "archive": _archive,
    "trash": _trash,
    "mark-read": _mark_read,
    "mark-unread": _mark_unread,
}

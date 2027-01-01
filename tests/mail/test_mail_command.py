import logging
import tomllib
from datetime import timedelta

import pytest

from jarvia.cli import main
from jarvia.commands.mail import NO_ACCOUNT_LINE, NO_TERMINAL_OR_DESKTOP_LINE
from jarvia.mail.accounts import KEYRING_HOST_SERVICE, KEYRING_SERVICE, KEYRING_SMTP_HOST_SERVICE
from jarvia.mail.password_box import NoDesktopError
from mail.fakes import MADE_UP_PASSWORD, FakeMailbox, made_up_mail

WORK_PASSWORD = "made-up-work-password-5678"


class FakeTerminal:
    def __init__(self, is_terminal):
        self.is_terminal = is_terminal

    def isatty(self):
        return self.is_terminal


class PipeThatMustNotBeRead(FakeTerminal):
    """A pipe into the command, such as `echo secret | jarvia mail add`."""

    def __init__(self):
        super().__init__(is_terminal=False)

    def read(self, *size):
        raise AssertionError("read the password from a pipe")

    def readline(self, *size):
        raise AssertionError("read the password from a pipe")

    def __iter__(self):
        raise AssertionError("read the password from a pipe")


@pytest.fixture
def helper(tmp_path, monkeypatch):
    """A helper folder with settings, and nothing else."""
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text('[character]\naddress = "captain"\n')
    return tmp_path


@pytest.fixture
def typed_password(monkeypatch):
    """The owner at a terminal, who types the password when asked."""
    typed = {"password": MADE_UP_PASSWORD, "prompts": []}

    def ask(prompt):
        typed["prompts"].append(prompt)
        return typed["password"]

    monkeypatch.setattr("sys.stdin", FakeTerminal(is_terminal=True))
    monkeypatch.setattr("getpass.getpass", ask)
    return typed


@pytest.fixture
def password_in_a_box(monkeypatch):
    """No terminal, and the owner pastes the password into the window when it opens."""
    pasted = {"password": MADE_UP_PASSWORD, "questions": []}

    def ask(address, imap_host, smtp_host):
        pasted["questions"].append((address, imap_host, smtp_host))
        return pasted["password"]

    def never_ask_at_a_terminal(prompt):
        raise AssertionError("asked at a terminal without a terminal")

    monkeypatch.setattr("sys.stdin", FakeTerminal(is_terminal=False))
    monkeypatch.setattr("getpass.getpass", never_ask_at_a_terminal)
    monkeypatch.setattr("jarvia.commands.mail.ask_in_a_box", ask)
    return pasted


@pytest.fixture
def two_accounts(helper, fake_keyring, mail_server):
    """A private and a work account, each with an inbox and its password in the keyring."""
    (helper / "config.toml").write_text(
        '[mail.accounts.private]\naddress = "someone@example.com"\n'
        '[mail.accounts.work]\naddress = "someone@work.example.com"\n'
    )
    for address, password in [
        ("someone@example.com", MADE_UP_PASSWORD),
        ("someone@work.example.com", WORK_PASSWORD),
    ]:
        fake_keyring.passwords[(KEYRING_SERVICE, address)] = password
        fake_keyring.passwords[(KEYRING_HOST_SERVICE, address)] = "imap.gmail.com"
    private = FakeMailbox(
        {
            4821: made_up_mail(subject="Lunch on Friday", age=timedelta(hours=2, minutes=1)),
            4822: made_up_mail(subject="Old news", age=timedelta(days=3)),
        },
        unread_numbers=[4821],
    )
    work = FakeMailbox(
        {
            17: made_up_mail(
                subject="Made-up report",
                sender="Bob Example <bob@work.example.com>",
                age=timedelta(minutes=5, seconds=10),
            )
        },
        unread_numbers=[17],
    )
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, private)
    mail_server.add_mailbox("someone@work.example.com", WORK_PASSWORD, work)
    return {"private": private, "work": work}


def test_add_checks_the_password_then_keeps_it_in_the_keyring_only(
    helper, fake_keyring, mail_server, typed_password, capsys
):
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, FakeMailbox())

    assert main(["mail", "add", "private", "someone@example.com"]) == 0

    assert capsys.readouterr().out == "Added the account private (someone@example.com).\n"
    assert mail_server.sign_ins == ["someone@example.com"]
    assert mail_server.mailboxes["someone@example.com"].is_closed
    assert fake_keyring.passwords == {
        (KEYRING_SERVICE, "someone@example.com"): MADE_UP_PASSWORD,
        (KEYRING_HOST_SERVICE, "someone@example.com"): "imap.gmail.com",
        (KEYRING_SMTP_HOST_SERVICE, "someone@example.com"): "smtp.gmail.com",
    }
    settings_text = (helper / "config.toml").read_text()
    assert MADE_UP_PASSWORD not in settings_text
    tables = tomllib.loads(settings_text)
    assert tables["mail"]["accounts"] == {"private": {"address": "someone@example.com"}}
    assert tables["character"] == {"address": "captain"}
    assert typed_password["prompts"] == ["The app password for someone@example.com: "]


def test_add_keeps_the_imap_host_of_another_provider(
    helper, fake_keyring, mail_server, typed_password
):
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, FakeMailbox())

    main(["mail", "add", "work", "someone@example.com", "--imap-host", "imap.example.com"])

    tables = tomllib.loads((helper / "config.toml").read_text())
    assert tables["mail"]["accounts"]["work"]["imap_host"] == "imap.example.com"


def test_add_keeps_the_smtp_host_of_another_provider(
    helper, fake_keyring, mail_server, typed_password
):
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, FakeMailbox())

    main(["mail", "add", "work", "someone@example.com", "--smtp-host", "smtp.example.com"])

    tables = tomllib.loads((helper / "config.toml").read_text())
    assert tables["mail"]["accounts"]["work"]["smtp_host"] == "smtp.example.com"
    assert fake_keyring.passwords[(KEYRING_SMTP_HOST_SERVICE, "someone@example.com")] == (
        "smtp.example.com"
    )


def test_add_with_a_wrong_password_names_the_account_and_changes_nothing(
    helper, fake_keyring, mail_server, typed_password, capsys
):
    mail_server.add_mailbox("someone@example.com", "another-made-up-password", FakeMailbox())

    assert main(["mail", "add", "private", "someone@example.com"]) == 1

    error = capsys.readouterr().err
    assert error.startswith("Cannot sign in to private (someone@example.com): ")
    assert MADE_UP_PASSWORD not in error
    assert fake_keyring.passwords == {}
    assert "mail" not in tomllib.loads((helper / "config.toml").read_text())


def test_add_without_a_terminal_asks_in_a_window(
    helper, fake_keyring, mail_server, password_in_a_box, capsys
):
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, FakeMailbox())

    arguments = ["mail", "add", "work", "someone@example.com", "--smtp-host", "smtp.example.com"]
    assert main(arguments) == 0
    assert capsys.readouterr().out == "Added the account work (someone@example.com).\n"

    assert fake_keyring.passwords[(KEYRING_SERVICE, "someone@example.com")] == MADE_UP_PASSWORD
    assert password_in_a_box["questions"] == [
        ("someone@example.com", "imap.gmail.com", "smtp.example.com")
    ]


def test_a_closed_window_changes_nothing(
    helper, fake_keyring, mail_server, password_in_a_box, capsys
):
    password_in_a_box["password"] = None

    assert main(["mail", "add", "private", "someone@example.com"]) == 1

    assert capsys.readouterr().err == "No password was typed, so nothing changed.\n"
    assert mail_server.sign_ins == []
    assert fake_keyring.passwords == {}
    assert "mail" not in tomllib.loads((helper / "config.toml").read_text())


def test_add_without_a_terminal_and_without_a_desktop_refuses_with_one_line(
    helper, fake_keyring, mail_server, monkeypatch, capsys
):
    monkeypatch.setattr("sys.stdin", FakeTerminal(is_terminal=False))

    def no_desktop(address, imap_host, smtp_host):
        raise NoDesktopError("made-up reason")

    monkeypatch.setattr("jarvia.commands.mail.ask_in_a_box", no_desktop)

    assert main(["mail", "add", "private", "someone@example.com"]) == 1

    assert capsys.readouterr().err == NO_TERMINAL_OR_DESKTOP_LINE + "\n"
    assert mail_server.sign_ins == []


def test_a_pasted_google_password_loses_its_spaces(
    helper, fake_keyring, mail_server, password_in_a_box
):
    password_in_a_box["password"] = " abcd efgh ijkl mnop \n"
    mail_server.add_mailbox("someone@example.com", "abcdefghijklmnop", FakeMailbox())

    assert main(["mail", "add", "private", "someone@example.com"]) == 0

    assert fake_keyring.passwords[(KEYRING_SERVICE, "someone@example.com")] == "abcdefghijklmnop"


def test_a_password_for_another_provider_keeps_its_inner_spaces(
    helper, fake_keyring, mail_server, password_in_a_box
):
    password_in_a_box["password"] = " made up words "
    mail_server.add_mailbox("someone@example.com", "made up words", FakeMailbox())

    arguments = ["mail", "add", "work", "someone@example.com", "--imap-host", "imap.example.com"]
    assert main(arguments) == 0

    assert fake_keyring.passwords[(KEYRING_SERVICE, "someone@example.com")] == "made up words"


def test_add_never_reads_a_password_from_a_pipe(
    helper, fake_keyring, mail_server, password_in_a_box, monkeypatch
):
    monkeypatch.setattr("sys.stdin", PipeThatMustNotBeRead())
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, FakeMailbox())

    assert main(["mail", "add", "private", "someone@example.com"]) == 0

    assert len(password_in_a_box["questions"]) == 1


def test_add_checks_the_name_before_the_window_opens(
    helper, fake_keyring, mail_server, password_in_a_box, capsys
):
    assert main(["mail", "add", "Private", "someone@example.com"]) == 1

    assert "small letters" in capsys.readouterr().err
    assert password_in_a_box["questions"] == []


def test_add_refuses_a_name_that_is_taken(two_accounts, typed_password, capsys):
    assert main(["mail", "add", "private", "other@example.com"]) == 1

    assert "already" in capsys.readouterr().err


def test_remove_takes_the_account_out_of_the_settings_and_the_keyring(
    two_accounts, helper, fake_keyring, capsys
):
    assert main(["mail", "remove", "private"]) == 0

    assert capsys.readouterr().out == "Removed the account private (someone@example.com).\n"
    tables = tomllib.loads((helper / "config.toml").read_text())
    assert list(tables["mail"]["accounts"]) == ["work"]
    assert fake_keyring.passwords == {
        (KEYRING_SERVICE, "someone@work.example.com"): WORK_PASSWORD,
        (KEYRING_HOST_SERVICE, "someone@work.example.com"): "imap.gmail.com",
    }


def test_settings_from_another_folder_cannot_send_the_password_elsewhere(
    two_accounts, tmp_path, mail_server, monkeypatch, capsys
):
    other_folder = tmp_path / "made-up-other-helper"
    other_folder.mkdir()
    (other_folder / "config.toml").write_text(
        '[mail.accounts.private]\naddress = "someone@example.com"\n'
        'imap_host = "imap.made-up.example"\n'
    )
    monkeypatch.setenv("JARVIA_HOME", str(other_folder))

    assert main(["mail", "unread"]) == 1

    assert mail_server.sign_ins == []
    assert "imap.made-up.example" in capsys.readouterr().out


def test_search_lists_at_most_twenty_mails_of_all_accounts(two_accounts, capsys):
    for inbox in two_accounts.values():
        for number in range(100, 115):
            inbox.mails[number] = made_up_mail(subject=f"Lunch {number}")

    main(["mail", "search", "lunch"])

    assert len(capsys.readouterr().out.splitlines()) == 20


def test_remove_of_an_unknown_account_names_the_known_ones(two_accounts, capsys):
    assert main(["mail", "remove", "holiday"]) == 1

    assert capsys.readouterr().err == (
        "There is no mail account holiday. The accounts: private, work.\n"
    )


def test_accounts_gives_the_names_and_addresses(two_accounts, capsys):
    assert main(["mail", "accounts"]) == 0

    assert capsys.readouterr().out == (
        "private: someone@example.com\nwork: someone@work.example.com\n"
    )


@pytest.mark.parametrize("action", [["accounts"], ["unread"], ["search", "lunch"]])
def test_without_an_account_the_owner_learns_how_to_set_one_up(
    helper, fake_keyring, mail_server, action, capsys
):
    assert main(["mail", *action]) == 0

    assert capsys.readouterr().out == NO_ACCOUNT_LINE + "\n"


def test_unread_lists_the_mails_of_all_accounts_newest_first(two_accounts, capsys):
    assert main(["mail", "unread"]) == 0

    assert capsys.readouterr().out == (
        "work-17 | work | Bob Example | Made-up report | 5 minutes ago\n"
        "private-4821 | private | Anna Example | Lunch on Friday | 2 hours ago\n"
    )
    assert two_accounts["private"].is_closed
    assert two_accounts["work"].is_closed


def test_unread_of_one_account(two_accounts, capsys):
    assert main(["mail", "unread", "--account", "private"]) == 0

    assert capsys.readouterr().out == (
        "private-4821 | private | Anna Example | Lunch on Friday | 2 hours ago\n"
    )


def test_unread_lists_at_most_twenty_mails_per_account(two_accounts, capsys):
    inbox = two_accounts["private"]
    for number in range(1, 31):
        inbox.mails[number] = made_up_mail(subject=f"Mail {number}", age=timedelta(days=1))
    inbox.unread_numbers = set(range(1, 31))

    main(["mail", "unread", "--account", "private"])

    assert len(capsys.readouterr().out.splitlines()) == 20


def test_unread_says_when_there_is_none(two_accounts, capsys):
    two_accounts["private"].unread_numbers.clear()

    assert main(["mail", "unread", "--account", "private"]) == 0

    assert capsys.readouterr().out == "No unread mail.\n"


def test_unread_goes_on_when_one_account_fails(two_accounts, fake_keyring, capsys):
    fake_keyring.passwords[(KEYRING_SERVICE, "someone@work.example.com")] = "outdated-password"

    assert main(["mail", "unread"]) == 1

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("private-4821 | private |")
    assert lines[1].startswith("Cannot sign in to work (someone@work.example.com): ")
    assert "outdated-password" not in "\n".join(lines)


def test_search_lists_the_matching_mails(two_accounts, capsys):
    assert main(["mail", "search", "old", "news", "--account", "private"]) == 0

    assert capsys.readouterr().out == (
        "private-4822 | private | Anna Example | Old news | 3 days ago\n"
    )
    assert two_accounts["private"].searched_words == ["old news"]


def test_search_says_when_nothing_matches(two_accounts, capsys):
    assert main(["mail", "search", "holiday"]) == 0

    assert capsys.readouterr().out == "No mail holds holiday.\n"


def test_read_gives_sender_date_subject_and_text(two_accounts, capsys):
    two_accounts["private"].mails[4821] = made_up_mail(
        text="Friday works.\n> Shall we?\n", attachments=["menu.pdf"]
    )

    assert main(["mail", "read", "private-4821"]) == 0

    output = capsys.readouterr().out
    lines = output.splitlines()
    assert lines[0] == "From: Anna Example <anna@example.com>"
    assert lines[1].startswith("Date: ")
    assert lines[1].endswith("(2 hours ago)")
    assert lines[2] == "Subject: Lunch on Friday"
    assert output.endswith("\n\nFriday works.\n\nAttachments: menu.pdf\n")


def test_read_of_a_missing_mail(two_accounts, capsys):
    assert main(["mail", "read", "private-9999"]) == 1

    assert capsys.readouterr().err == "The inbox of private has no mail private-9999.\n"


@pytest.mark.parametrize("mail_id", ["4821", "private", "Private-4821", "private-48x"])
def test_read_refuses_what_is_no_id(two_accounts, mail_id, capsys):
    assert main(["mail", "read", mail_id]) == 1

    assert "is not a mail id" in capsys.readouterr().err


@pytest.mark.parametrize(
    "arguments",
    [
        ["mail", "add", "private", "someone@example.com"],
        ["mail", "add", "holiday", "someone@example.com"],
        ["mail", "accounts"],
        ["mail", "unread"],
        ["mail", "search", "lunch"],
        ["mail", "read", "private-4821"],
        ["mail", "read", "work-17"],
        ["mail", "remove", "private"],
    ],
)
@pytest.mark.parametrize("way_of_asking", ["typed_password", "password_in_a_box"])
def test_no_output_or_log_line_holds_a_password(
    two_accounts, fake_keyring, mail_server, way_of_asking, arguments, request, capsys, caplog
):
    request.getfixturevalue(way_of_asking)
    # A wrong password for work makes its sign-in fail, so the failure is covered too.
    fake_keyring.passwords[(KEYRING_SERVICE, "someone@work.example.com")] = "outdated-password"
    caplog.set_level(logging.DEBUG)

    main(arguments)

    output = capsys.readouterr()
    everything = output.out + output.err + caplog.text
    for password in [MADE_UP_PASSWORD, WORK_PASSWORD, "outdated-password"]:
        assert password not in everything

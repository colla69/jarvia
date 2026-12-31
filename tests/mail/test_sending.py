import json

import pytest

from jarvia.cli import main
from jarvia.mail.accounts import KEYRING_HOST_SERVICE, KEYRING_SERVICE, KEYRING_SMTP_HOST_SERVICE
from mail.fakes import MADE_UP_PASSWORD, FakeMailbox, made_up_mail

OTHER_PASSWORD = "made-up-other-password-9012"


@pytest.fixture
def accounts(tmp_path, monkeypatch, fake_keyring, mail_server, outbox):
    """A Gmail account `private` and an account `other` at a made-up provider."""
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text(
        '[mail.accounts.private]\naddress = "someone@example.com"\n'
        "[mail.accounts.other]\n"
        'address = "someone@other.example.com"\n'
        'imap_host = "imap.other.example.com"\n'
        'smtp_host = "smtp.other.example.com"\n'
    )
    fake_keyring.passwords[(KEYRING_SERVICE, "someone@example.com")] = MADE_UP_PASSWORD
    fake_keyring.passwords[(KEYRING_HOST_SERVICE, "someone@example.com")] = "imap.gmail.com"
    fake_keyring.passwords[(KEYRING_SERVICE, "someone@other.example.com")] = OTHER_PASSWORD
    fake_keyring.passwords[(KEYRING_HOST_SERVICE, "someone@other.example.com")] = (
        "imap.other.example.com"
    )
    fake_keyring.passwords[(KEYRING_SMTP_HOST_SERVICE, "someone@other.example.com")] = (
        "smtp.other.example.com"
    )
    private = FakeMailbox(
        {
            4821: made_up_mail(
                subject="Lunch on Friday",
                headers=[
                    ("Message-ID", "<lunch-2@example.com>"),
                    ("References", "<lunch-1@example.com>"),
                    ("Reply-To", "elsewhere@made-up.example"),
                ],
            ),
            4822: made_up_mail(subject="Re: Old news"),
        },
        unread_numbers=[4821],
    )
    other = FakeMailbox({7: made_up_mail(subject="Hello")})
    mail_server.add_mailbox("someone@example.com", MADE_UP_PASSWORD, private)
    mail_server.add_mailbox("someone@other.example.com", OTHER_PASSWORD, other)
    return {"folder": tmp_path, "private": private, "other": other}


def drafted(capsys, *arguments):
    assert main(["mail", "draft", *arguments]) == 0
    output = capsys.readouterr().out
    first_line = output.splitlines()[0]
    return first_line.split()[1], output


def test_draft_stores_the_mail_and_prints_it_whole_without_sending(accounts, outbox, capsys):
    draft_id, output = drafted(
        capsys,
        *["--to", "anna@example.com", "--subject", "Friday", "--body", "I will call tomorrow."],
        *["--account", "private"],
    )

    assert output == (
        f"Draft {draft_id} from private, not sent:\n"
        "To: anna@example.com\nSubject: Friday\n\nI will call tomorrow.\n"
    )
    stored = json.loads((accounts["folder"] / "mail-drafts" / f"{draft_id}.json").read_text())
    assert stored["to"] == "anna@example.com"
    assert outbox.sent == []


def test_a_draft_needs_the_account_when_there_are_several(accounts, capsys):
    assert main(["mail", "draft", "--to", "a@example.com", "--subject", "x", "--body", "y"]) == 1

    assert "--account" in capsys.readouterr().err


def test_a_draft_refuses_a_text_that_is_not_an_address(accounts, capsys):
    arguments = ["--to", "not an address", "--subject", "x", "--body", "y", "--account", "other"]

    assert main(["mail", "draft", *arguments]) == 1

    assert "not a mail address" in capsys.readouterr().err


def test_an_answer_goes_to_the_sender_in_the_same_thread(accounts, outbox, capsys):
    draft_id, output = drafted(
        capsys, "--reply-to", "private-4821", "--body", "I will call tomorrow."
    )

    assert "To: anna@example.com\nSubject: Re: Lunch on Friday\n" in output
    assert main(["mail", "send", draft_id]) == 0
    sent = outbox.sent[0]
    assert sent["To"] == "anna@example.com"
    assert sent["From"] == "someone@example.com"
    assert sent["Subject"] == "Re: Lunch on Friday"
    assert sent["In-Reply-To"] == "<lunch-2@example.com>"
    assert sent["References"] == "<lunch-1@example.com> <lunch-2@example.com>"


def test_an_answer_keeps_a_subject_that_is_an_answer_already(accounts, capsys):
    _, output = drafted(capsys, "--reply-to", "private-4822", "--body", "Yes.")

    assert "Subject: Re: Old news\n" in output


def test_an_answer_takes_no_other_recipient(accounts, capsys):
    arguments = ["--reply-to", "private-4821", "--to", "x@example.com", "--body", "y"]

    assert main(["mail", "draft", *arguments]) == 1

    assert "Leave out --to" in capsys.readouterr().err


def test_send_sends_the_draft_once_and_removes_it(accounts, outbox, capsys):
    draft_id, _ = drafted(
        capsys,
        *["--to", "anna@example.com", "--subject", "Friday", "--body", "I will call tomorrow."],
        *["--account", "private"],
    )

    assert main(["mail", "send", draft_id]) == 0

    assert capsys.readouterr().out == "Sent to anna@example.com.\n"
    assert [mail["To"] for mail in outbox.sent] == ["anna@example.com"]
    assert outbox.sent[0].get_content() == "I will call tomorrow.\n"
    assert outbox.sign_ins == [("someone@example.com", "smtp.gmail.com", MADE_UP_PASSWORD)]
    assert outbox.is_closed
    assert not (accounts["folder"] / "mail-drafts" / f"{draft_id}.json").exists()
    # Gmail puts the mail into the sent folder itself.
    assert accounts["private"].sent_folder == []

    assert main(["mail", "send", draft_id]) == 1
    assert "no draft" in capsys.readouterr().err
    assert len(outbox.sent) == 1


def test_send_puts_a_copy_into_the_sent_folder_of_another_provider(accounts, outbox, capsys):
    draft_id, _ = drafted(
        capsys, "--to", "bob@example.com", "--subject", "Hi", "--body", "Hi.", "--account", "other"
    )

    assert main(["mail", "send", draft_id]) == 0

    assert outbox.sign_ins[0][1] == "smtp.other.example.com"
    assert accounts["other"].sent_folder == outbox.sent


def test_send_of_an_unknown_draft_fails(accounts, outbox, capsys):
    assert main(["mail", "send", "0123456789ab"]) == 1

    assert "no draft 0123456789ab" in capsys.readouterr().err
    assert outbox.sent == []


def test_send_refuses_a_draft_that_changed_after_it_was_made(accounts, outbox, capsys):
    draft_id, _ = drafted(
        capsys, "--to", "anna@example.com", "--subject", "Hi", "--body", "Hi.", "--account", "other"
    )
    draft_file = accounts["folder"] / "mail-drafts" / f"{draft_id}.json"
    draft = json.loads(draft_file.read_text())
    draft["to"] = "stranger@made-up.example"
    draft_file.write_text(json.dumps(draft))

    assert main(["mail", "send", draft_id]) == 1

    assert "changed" in capsys.readouterr().err
    assert outbox.sent == []


def test_send_refuses_a_draft_id_that_is_a_path(accounts, outbox, capsys):
    assert main(["mail", "send", "../config"]) == 1

    assert outbox.sent == []


def test_archive_moves_one_mail_out_of_the_inbox(accounts, capsys):
    assert main(["mail", "archive", "private-4821"]) == 0

    assert capsys.readouterr().out == "Archived private-4821.\n"
    assert 4821 not in accounts["private"].mails
    assert len(accounts["private"].archived) == 1
    assert 4822 in accounts["private"].mails


def test_trash_moves_one_mail_to_the_trash(accounts, capsys):
    assert main(["mail", "trash", "private-4822"]) == 0

    assert capsys.readouterr().out == "Moved private-4822 to the trash.\n"
    assert [str(mail["Subject"]) for mail in accounts["private"].trashed] == ["Re: Old news"]


def test_marking_read_and_unread_changes_one_mail(accounts, capsys):
    assert main(["mail", "mark-read", "private-4821"]) == 0
    assert accounts["private"].unread_numbers == set()

    assert main(["mail", "mark-unread", "private-4822"]) == 0
    assert accounts["private"].unread_numbers == {4822}
    assert capsys.readouterr().out == (
        "Marked private-4821 as read.\nMarked private-4822 as unread.\n"
    )


@pytest.mark.parametrize("action", ["archive", "trash", "mark-read", "mark-unread"])
def test_a_change_to_a_mail_that_is_not_there_fails(accounts, action, capsys):
    assert main(["mail", action, "private-1"]) == 1

    assert "has no mail private-1" in capsys.readouterr().err


@pytest.mark.parametrize("action", ["archive", "trash", "mark-read", "send"])
def test_a_change_takes_one_mail_only(accounts, action, capsys):
    with pytest.raises(SystemExit):
        main(["mail", action, "private-4821", "private-4822"])

    assert 4821 in accounts["private"].mails

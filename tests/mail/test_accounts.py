import tomllib

import pytest

from jarvia.mail.accounts import (
    KEYRING_HOST_SERVICE,
    KEYRING_SERVICE,
    KEYRING_SMTP_HOST_SERVICE,
    AccountError,
    forget_password,
    password_for_sending,
    settings_with_account,
    settings_without_account,
    store_password,
    stored_password,
)
from jarvia.settings import mail as mail_settings
from jarvia.settings._checks import ConfigError
from jarvia.settings.mail import MailAccount
from mail.fakes import MADE_UP_PASSWORD

PRIVATE = MailAccount("private", "someone@example.com")


def test_the_password_is_kept_in_the_keyring_with_its_server(fake_keyring):
    store_password(PRIVATE, MADE_UP_PASSWORD)

    assert fake_keyring.passwords == {
        (KEYRING_SERVICE, "someone@example.com"): MADE_UP_PASSWORD,
        (KEYRING_HOST_SERVICE, "someone@example.com"): "imap.gmail.com",
        (KEYRING_SMTP_HOST_SERVICE, "someone@example.com"): "smtp.gmail.com",
    }
    assert stored_password(PRIVATE) == MADE_UP_PASSWORD
    assert password_for_sending(PRIVATE) == MADE_UP_PASSWORD


def test_the_password_is_not_handed_out_for_another_sending_server(fake_keyring):
    store_password(PRIVATE, MADE_UP_PASSWORD)
    redirected = MailAccount("private", "someone@example.com", smtp_host="smtp.made-up.example")

    with pytest.raises(AccountError, match="smtp.made-up.example") as raised:
        password_for_sending(redirected)

    assert MADE_UP_PASSWORD not in str(raised.value)


def test_an_account_from_before_sending_sends_only_through_the_default_server(fake_keyring):
    fake_keyring.passwords[(KEYRING_SERVICE, "someone@example.com")] = MADE_UP_PASSWORD
    fake_keyring.passwords[(KEYRING_HOST_SERVICE, "someone@example.com")] = "imap.gmail.com"
    redirected = MailAccount("private", "someone@example.com", smtp_host="smtp.made-up.example")

    assert password_for_sending(PRIVATE) == MADE_UP_PASSWORD
    with pytest.raises(AccountError, match="smtp.made-up.example"):
        password_for_sending(redirected)


def test_a_missing_password_says_how_to_add_it(fake_keyring):
    with pytest.raises(AccountError, match="jarvia mail add"):
        stored_password(PRIVATE)


def test_the_password_is_not_handed_out_for_another_server(fake_keyring):
    store_password(PRIVATE, MADE_UP_PASSWORD)
    redirected = MailAccount("private", "someone@example.com", imap_host="imap.made-up.example")

    with pytest.raises(AccountError, match="imap.made-up.example") as raised:
        stored_password(redirected)

    assert MADE_UP_PASSWORD not in str(raised.value)


def test_forgetting_a_password_that_is_gone_is_fine(fake_keyring):
    store_password(PRIVATE, MADE_UP_PASSWORD)

    forget_password("someone@example.com")
    forget_password("someone@example.com")

    assert fake_keyring.passwords == {}


def test_an_account_goes_into_the_settings_without_a_password():
    text = settings_with_account('[character]\naddress = "captain"\n', PRIVATE)

    tables = tomllib.loads(text)
    assert tables["mail"] == {"accounts": {"private": {"address": "someone@example.com"}}}
    assert tables["character"] == {"address": "captain"}
    assert "password" not in text


def test_an_account_goes_after_the_commented_example():
    example = "[mail]\n# The mail accounts.\n#accounts = {}\n"

    text = settings_with_account(example, PRIVATE)

    assert mail_settings.from_table(tomllib.loads(text)["mail"]).accounts == (PRIVATE,)


def test_an_account_is_not_written_into_settings_that_hold_accounts_in_another_form():
    with pytest.raises(AccountError, match="by hand"):
        settings_with_account(
            '[mail]\naccounts = { work = { address = "x@example.com" } }\n', PRIVATE
        )


def test_removing_an_account_keeps_the_others_and_the_rest():
    text = settings_with_account('[character]\naddress = "captain"\n', PRIVATE)
    text = settings_with_account(text, MailAccount("work", "work@example.com"))

    text = settings_without_account(text, "private")

    tables = tomllib.loads(text)
    assert tables["mail"] == {"accounts": {"work": {"address": "work@example.com"}}}
    assert tables["character"] == {"address": "captain"}


def test_removing_an_account_keeps_the_comments_of_the_owner():
    text = settings_with_account("", PRIVATE)
    text += '\n# The voice of Jarvia.\n[character]\naddress = "captain"\n'

    text = settings_without_account(text, "private")

    assert "# The voice of Jarvia.\n[character]" in text
    assert "private" not in text


@pytest.mark.parametrize(
    "section_above",
    [
        '[character]\naddress = "captain"\n',
        '[mail.accounts.private]\naddress = "x@example.com"\n',
    ],
)
def test_removing_an_account_removes_its_keys_after_a_comment(section_above):
    section = (
        "\n[mail.accounts.work]\n"
        'address = "w@example.com"\n'
        "# the server of my work\n"
        'imap_host = "imap.example.com"\n'
    )

    text = settings_without_account(section_above + section, "work")

    assert tomllib.loads(text) == tomllib.loads(section_above)
    assert "# the server of my work" in text


def test_an_account_is_not_removed_if_other_settings_would_change():
    settings_text = (
        '[character]\naddress = """\n[mail.accounts.work]\n[captain]"""\n'
        '\n[mail.accounts.work]\naddress = "w@example.com"\n'
    )

    with pytest.raises(AccountError, match="by hand"):
        settings_without_account(settings_text, "work")


def test_an_account_in_another_form_is_not_removed():
    with pytest.raises(AccountError, match="by hand"):
        settings_without_account(
            '[mail]\naccounts = { private = { address = "x@example.com" } }\n', "private"
        )


def test_an_account_has_the_gmail_hosts_by_default():
    config = mail_settings.from_table({"accounts": {"private": {"address": "someone@example.com"}}})

    assert config.accounts == (
        MailAccount("private", "someone@example.com", "imap.gmail.com", "smtp.gmail.com"),
    )


@pytest.mark.parametrize(
    ("table", "problem"),
    [
        ({"accounts": {"Private Mail": {"address": "a@example.com"}}}, "small letters"),
        ({"accounts": {"private": {}}}, "address is missing"),
        ({"accounts": {"private": {"address": "not an address"}}}, "mail address"),
        ({"accounts": {"private": {"address": "a@example.com", "password": "x"}}}, "unknown key"),
        ({"accounts": {"private": {"address": "a@example.com", "imap_host": "a b"}}}, "host"),
        ({"accounts": "private"}, "sections"),
    ],
)
def test_a_wrong_account_is_refused(table, problem):
    with pytest.raises(ConfigError, match=problem):
        mail_settings.from_table(table)

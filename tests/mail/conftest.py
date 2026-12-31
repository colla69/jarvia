import keyring
import pytest

from mail.fakes import FakeKeyring, FakeMailServer


@pytest.fixture
def fake_keyring():
    previous = keyring.get_keyring()
    fake = FakeKeyring()
    keyring.set_keyring(fake)
    yield fake
    keyring.set_keyring(previous)


@pytest.fixture
def mail_server(monkeypatch):
    server = FakeMailServer()
    monkeypatch.setattr("jarvia.commands.mail.open_mailbox", server.sign_in)
    return server

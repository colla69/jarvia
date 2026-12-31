import keyring
import pytest

from mail.fakes import FakeKeyring, FakeMailServer, FakeOutbox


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


@pytest.fixture
def outbox(monkeypatch):
    fake = FakeOutbox()
    monkeypatch.setattr("jarvia.commands.mail.open_outbox", fake.sign_in)
    return fake

import time

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from jarvia.mail import password_box  # noqa: E402
from jarvia.mail.password_box import (  # noqa: E402
    WINDOW_TITLE,
    NoDesktopError,
    ask_for_password,
    build_password_dialog,
)

WAIT_SECONDS = 2


@pytest.fixture(scope="module")
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def dialog(application):
    built = build_password_dialog("someone@example.com", "imap.example.com", "smtp.example.com")
    yield built
    built.deleteLater()


def test_the_window_names_the_address_and_both_hosts(dialog):
    text = dialog.findChild(QtWidgets.QLabel).text()

    assert dialog.windowTitle() == WINDOW_TITLE
    assert "someone@example.com" in text
    assert "imap.example.com" in text
    assert "smtp.example.com" in text


def test_the_window_hides_the_letters(dialog):
    line = dialog.findChild(QtWidgets.QLineEdit)

    assert line.echoMode() == QtWidgets.QLineEdit.EchoMode.Password


def test_the_window_closes_by_itself_after_the_longest_wait(application):
    dialog = build_password_dialog(
        "someone@example.com", "imap.example.com", "smtp.example.com", longest_wait_seconds=0.05
    )
    closed = []
    dialog.rejected.connect(lambda: closed.append(True))

    give_up_at = time.monotonic() + WAIT_SECONDS
    while not closed and time.monotonic() < give_up_at:
        application.processEvents()
        time.sleep(0.01)

    assert closed
    dialog.deleteLater()


def test_no_desktop_on_linux_is_an_error_before_qt_starts(monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    def qt_must_not_start(*arguments, **options):
        raise AssertionError("Qt started without a desktop")

    monkeypatch.setattr(password_box, "build_password_dialog", qt_must_not_start)
    monkeypatch.setattr(QtWidgets, "QApplication", qt_must_not_start)

    with pytest.raises(NoDesktopError):
        ask_for_password("someone@example.com", "imap.example.com", "smtp.example.com")

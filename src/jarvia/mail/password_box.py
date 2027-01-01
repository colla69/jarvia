"""A small window of Jarvia in which the owner pastes the app password of a mail account.

`jarvia mail add` opens it when it runs without a terminal, such as from the helper session.
The password goes from the window straight to the command, so the helper session never sees it.
"""

import os
import sys

# The Bash tool of Claude Code stops a command after two minutes. The window closes before that,
# so that the command can still say that no password was typed.
LONGEST_WAIT_FOR_PASSWORD_SECONDS = 100

WINDOW_TITLE = "Jarvia: mail password"


class NoDesktopError(Exception):
    """There is no desktop on which the window could open."""


def ask_for_password(address: str, imap_host: str, smtp_host: str) -> str | None:
    """What the owner typed into the window, or None when they closed it or the time ran out.

    Example: `ask_for_password("you@gmail.com", "imap.gmail.com", "smtp.gmail.com")`.
    Raise `NoDesktopError` when no window can open.
    """
    if not has_a_desktop():
        raise NoDesktopError("There is no desktop for the password window.")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as error:
        raise NoDesktopError(f"Qt cannot start: {error}") from None
    # Kept in a name, so that Qt does not end the application while the window is open.
    application = QApplication.instance() or QApplication([])
    dialog = build_password_dialog(address, imap_host, smtp_host)
    try:
        return typed_password(dialog)
    finally:
        dialog.deleteLater()
        application.processEvents()


def has_a_desktop() -> bool:
    """Whether a window can open. On Linux, Qt ends the process when there is no display."""
    if not sys.platform.startswith("linux"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def build_password_dialog(
    address: str,
    imap_host: str,
    smtp_host: str,
    longest_wait_seconds: float = LONGEST_WAIT_FOR_PASSWORD_SECONDS,
):
    """The window, built but not shown. It closes by itself after the longest wait."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QLineEdit, QVBoxLayout

    dialog = QDialog()
    dialog.setWindowTitle(WINDOW_TITLE)
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    explanation = QLabel(
        f"App password for {address}. It goes only to {imap_host} and {smtp_host}, "
        "and into the keyring of this system."
    )
    explanation.setWordWrap(True)
    password_line = QLineEdit()
    password_line.setEchoMode(QLineEdit.EchoMode.Password)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(explanation)
    layout.addWidget(password_line)
    layout.addWidget(buttons)
    closing_timer = QTimer(dialog)
    closing_timer.setSingleShot(True)
    closing_timer.timeout.connect(dialog.reject)
    closing_timer.start(int(longest_wait_seconds * 1000))
    return dialog


def typed_password(dialog) -> str | None:
    """Show the window until the owner answers. What they typed, or None."""
    from PySide6.QtWidgets import QDialog, QLineEdit

    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialog.findChild(QLineEdit).text()

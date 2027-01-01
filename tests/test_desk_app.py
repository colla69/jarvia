import threading
import uuid

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from jarvia.desk import app  # noqa: E402


class FakeTray:
    def hide(self):
        pass


@pytest.fixture
def window_at_the_start(monkeypatch, tmp_path):
    """Run the desk with a tray icon, and return the note of the window and if it is open."""
    monkeypatch.setattr(app, "instance_name", lambda: f"jarvia-test-{uuid.uuid4().hex[:12]}")
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(app, "_tray", lambda *_: FakeTray())

    def run(start_note):
        seen = []

        def converse(window):
            seen.append((window.shown_note, window.isVisible()))
            window.quit_requested.emit()

        app.run_desk("Friday", tmp_path, converse, start_note=start_note)
        return seen[0]

    return run


def test_a_start_note_opens_the_window_and_stands_in_it(window_at_the_start):
    text, is_open = window_at_the_start("A made-up note")

    assert "A made-up note" in text
    assert is_open


def test_without_a_start_note_the_window_stays_behind_the_tray_icon(window_at_the_start):
    assert window_at_the_start(None) == ("", False)


def test_the_desk_says_when_it_is_up(window_at_the_start, tmp_path):
    is_ready = threading.Event()
    seen = []

    def converse(window):
        seen.append(is_ready.wait(timeout=5))
        window.quit_requested.emit()

    app.run_desk("Friday", tmp_path, converse, on_ready=is_ready.set)

    assert seen == [True]

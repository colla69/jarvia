import os
import stat
import time
from pathlib import Path

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)

from jarvia.desk.screenshots import (  # noqa: E402
    remove_old_screenshots,
    save_screenshot,
    with_screenshots,
)

EIGHT_DAYS_SECONDS = 8 * 24 * 60 * 60


def a_picture():
    picture = QtGui.QImage(20, 10, QtGui.QImage.Format.Format_RGB32)
    picture.fill(QtGui.QColor("red"))
    return picture


def test_saves_a_picture_as_a_png_that_only_the_owner_can_read(tmp_path):
    folder = tmp_path / "screenshots"

    path = save_screenshot(folder, a_picture())

    assert path.parent == folder
    assert path.suffix == ".png"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    saved = QtGui.QImage(str(path))
    assert (saved.width(), saved.height()) == (20, 10)


def test_two_pictures_get_two_files(tmp_path):
    first = save_screenshot(tmp_path, a_picture())
    second = save_screenshot(tmp_path, a_picture())

    assert first != second
    assert first.exists() and second.exists()


def test_removes_only_old_pictures(tmp_path):
    old_picture = tmp_path / "old.png"
    new_picture = tmp_path / "new.png"
    old_note = tmp_path / "old.txt"
    for path in (old_picture, new_picture, old_note):
        path.write_bytes(b"")
    eight_days_ago = time.time() - EIGHT_DAYS_SECONDS
    os.utime(old_picture, (eight_days_ago, eight_days_ago))
    os.utime(old_note, (eight_days_ago, eight_days_ago))

    remove_old_screenshots(tmp_path)

    assert not old_picture.exists()
    assert new_picture.exists()
    assert old_note.exists()


def test_removing_from_a_missing_folder_does_nothing(tmp_path):
    remove_old_screenshots(tmp_path / "missing")


def test_names_each_picture_after_the_text():
    paths = [Path("/tmp/one.png"), Path("/tmp/two.png")]

    assert with_screenshots("What is this?", paths) == (
        "What is this?\n[screenshot: /tmp/one.png]\n[screenshot: /tmp/two.png]"
    )


def test_a_picture_without_a_text_gets_a_standard_text():
    assert with_screenshots("", [Path("/tmp/one.png")]) == (
        "Look at this screenshot.\n[screenshot: /tmp/one.png]"
    )


def test_a_text_without_pictures_stays_as_it_is():
    assert with_screenshots("Hello", []) == "Hello"

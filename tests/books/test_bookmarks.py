from pathlib import Path

import pytest

from jarvia.books.bookmarks import Bookmark, Bookmarks, NamedMark, Place

BOOK = Path("/made-up/voyage.epub")
OTHER_BOOK = Path("/made-up/island.epub")


@pytest.fixture
def path(tmp_path):
    return tmp_path / "bookmarks.json"


def test_everything_is_there_again_after_a_restart(path):
    mark = NamedMark("Voyage, The Sea", "2030-01-02", BOOK, Place(1, 1))
    bookmarks = Bookmarks(path)
    bookmarks.keep(BOOK, Place(2, 14), left_at=50.0)
    bookmarks.keep(OTHER_BOOK, Place(0, 3), left_at=60.0)
    bookmarks.add_mark(mark)
    bookmarks.keep_speed(90)

    loaded = Bookmarks(path)

    assert loaded.of(BOOK) == Bookmark(Place(2, 14), 50.0)
    assert loaded.of(OTHER_BOOK) == Bookmark(Place(0, 3), 60.0)
    assert loaded.last_book == OTHER_BOOK
    assert loaded.newest_mark == mark
    assert loaded.speed_in_percent == 90


def test_without_a_file_nothing_is_remembered(path):
    bookmarks = Bookmarks(path)

    assert bookmarks.last_book is None
    assert bookmarks.newest_mark is None
    assert bookmarks.of(BOOK) is None


def test_a_crash_in_the_middle_of_a_write_leaves_the_old_places(path, monkeypatch):
    Bookmarks(path).keep(BOOK, Place(2, 14), left_at=50.0)

    def write_half_and_crash(self, text, **options):
        with self.open("w") as file:
            file.write(text[: len(text) // 2])
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(Path, "write_text", write_half_and_crash)
        with pytest.raises(KeyboardInterrupt):
            Bookmarks(path).keep(BOOK, Place(3, 0), left_at=70.0)

    assert Bookmarks(path).of(BOOK) == Bookmark(Place(2, 14), 50.0)


@pytest.mark.parametrize("content", ["{half", "[]", '{"version": 99}'])
def test_a_broken_file_is_set_aside_and_named_in_the_log(path, caplog, content):
    path.write_text(content)

    bookmarks = Bookmarks(path)
    bookmarks.keep(BOOK, Place(0, 1), left_at=1.0)

    assert (path.parent / "bookmarks.json.broken").read_text() == content
    assert "bookmarks_broken" in caplog.text
    assert Bookmarks(path).of(BOOK) == Bookmark(Place(0, 1), 1.0)


def test_a_file_that_cannot_be_read_is_set_aside_and_not_replaced(path, monkeypatch, caplog):
    Bookmarks(path).keep(BOOK, Place(2, 14), left_at=50.0)
    old_content = path.read_text()

    def refuse(self, **options):
        raise PermissionError("made-up refusal")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", refuse)
        bookmarks = Bookmarks(path)
    bookmarks.keep(OTHER_BOOK, Place(0, 1), left_at=1.0)

    assert (path.parent / "bookmarks.json.broken").read_text() == old_content
    assert "bookmarks_not_read" in caplog.text


def test_a_file_that_cannot_be_written_is_logged_and_the_place_is_kept_in_memory(tmp_path, caplog):
    bookmarks = Bookmarks(tmp_path / "missing-folder" / "bookmarks.json")

    bookmarks.keep(BOOK, Place(0, 1), left_at=1.0)

    assert "bookmarks_not_written" in caplog.text
    assert bookmarks.of(BOOK) == Bookmark(Place(0, 1), 1.0)

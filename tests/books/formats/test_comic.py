import pytest

from jarvia.books.book import UnreadableBook
from jarvia.books.formats.comic import ComicFormat


def test_a_comic_is_listed_with_a_note_and_never_opened(tmp_path):
    # The file is no archive at all: a comic is never opened, so that does not matter.
    path = tmp_path / "Made-Up Heroes.cbr"
    path.write_bytes(b"not opened")

    details = ComicFormat().read_details(path)

    assert (details.title, details.note) == ("Made-Up Heroes", "a comic, which I cannot read aloud")
    with pytest.raises(UnreadableBook, match="This is a comic, which I cannot read aloud."):
        ComicFormat().read_chapters(path)

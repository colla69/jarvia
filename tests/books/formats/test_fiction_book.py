import zipfile

import pytest

from jarvia.books.book import UnreadableBook
from jarvia.books.formats.fiction_book import FictionBookFormat

BOOK = """<?xml version="1.0" encoding="utf-8"?>
<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0">
<description><title-info>
<author><first-name>Ada</first-name><last-name>Example</last-name></author>
<book-title>The Made-Up Forest</book-title>
</title-info></description>
<body>
<section><title><p>One</p></title><p>The trees were tall.</p><p>Dr. Fir waved.</p></section>
<section><title><p>Two</p></title><section><p>A nested part.</p></section></section>
</body>
<body name="notes"><section><p>A note.</p></section></body>
</FictionBook>
"""


@pytest.fixture
def forest(tmp_path):
    path = tmp_path / "forest.fb2"
    path.write_text(BOOK, encoding="utf-8")
    return path


def test_reads_title_and_author(forest):
    details = FictionBookFormat().read_details(forest)

    assert (details.title, details.author) == ("The Made-Up Forest", "Ada Example")


def test_each_section_of_the_first_body_is_a_chapter(forest):
    one, two = FictionBookFormat().read_chapters(forest)

    assert (one.title, one.sentences()) == ("One", ["The trees were tall.", "Dr. Fir waved."])
    assert (two.title, two.sentences()) == ("Two", ["A nested part."])


def test_a_zipped_book_is_read_too(tmp_path):
    path = tmp_path / "forest.fb2.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("forest.fb2", BOOK)

    assert FictionBookFormat().read_details(path).title == "The Made-Up Forest"
    assert len(FictionBookFormat().read_chapters(path)) == 2


def test_broken_xml_is_unreadable(tmp_path):
    path = tmp_path / "broken.fb2"
    path.write_text("<FictionBook>")

    with pytest.raises(UnreadableBook):
        FictionBookFormat().read_details(path)

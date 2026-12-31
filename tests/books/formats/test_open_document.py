import pytest

from jarvia.books.book import PROTECTED_BOOK, UnreadableBook
from jarvia.books.formats.open_document import OpenDocumentFormat

from .made_up_files import write_zip

_TEXT = 'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
_OFFICE = 'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
CONTENT = (
    f"<office:document-content {_OFFICE} {_TEXT}><office:body><office:text>"
    '<text:h text:outline-level="1">First</text:h>'
    "<text:p>It was<text:s/>calm.<text:note><text:note-body><text:p>A note.</text:p>"
    "</text:note-body></text:note></text:p>"
    '<text:h text:outline-level="3">A part</text:h>'
    "<text:list><text:list-item><text:p>An item.</text:p></text:list-item></text:list>"
    '<text:h text:outline-level="2">Second</text:h><text:p>It was loud.</text:p>'
    "</office:text></office:body></office:document-content>"
)
META = (
    '<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/"><office:meta>'
    "<dc:title>Made-Up Weather</dc:title><dc:creator>Bea Sample</dc:creator>"
    "</office:meta></office:document-meta>"
)


def test_reads_title_and_author(tmp_path):
    path = write_zip(tmp_path / "weather.odt", {"content.xml": CONTENT, "meta.xml": META})

    details = OpenDocumentFormat().read_details(path)

    assert (details.title, details.author) == ("Made-Up Weather", "Bea Sample")


def test_headings_start_chapters_and_notes_are_left_out(tmp_path):
    path = write_zip(tmp_path / "weather.odt", {"content.xml": CONTENT})

    first, second = OpenDocumentFormat().read_chapters(path)

    assert (first.title, first.sentences()) == (
        "First",
        ["First", "It was calm.", "A part", "An item."],
    )
    assert (second.title, second.sentences()) == ("Second", ["Second", "It was loud."])


def test_text_that_the_writer_deleted_is_not_read(tmp_path):
    content = (
        f"<office:document-content {_OFFICE} {_TEXT}><office:body><office:text>"
        "<text:tracked-changes><text:changed-region><text:deletion><text:p>Deleted.</text:p>"
        "</text:deletion></text:changed-region></text:tracked-changes>"
        "<text:p>Kept.</text:p></office:text></office:body></office:document-content>"
    )
    path = write_zip(tmp_path / "draft.odt", {"content.xml": content})

    (chapter,) = OpenDocumentFormat().read_chapters(path)

    assert chapter.sentences() == ["Kept."]


@pytest.mark.parametrize("encoding", ["gb2312", "made-up-encoding"])
def test_an_odd_encoding_is_unreadable(tmp_path, encoding):
    meta = f'<?xml version="1.0" encoding="{encoding}"?><meta/>'
    path = write_zip(tmp_path / "odd.odt", {"meta.xml": meta})

    with pytest.raises(UnreadableBook):
        OpenDocumentFormat().read_details(path)


def test_an_encrypted_document_is_copy_protected(tmp_path):
    manifest = (
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        '<manifest:file-entry manifest:full-path="content.xml">'
        '<manifest:encryption-data manifest:checksum="x"/></manifest:file-entry>'
        "</manifest:manifest>"
    )
    path = write_zip(
        tmp_path / "locked.odt",
        {
            "content.xml": "scrambled",
            "meta.xml": "scrambled too",
            "META-INF/manifest.xml": manifest,
        },
    )

    assert OpenDocumentFormat().read_details(path).title == "locked"

    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        OpenDocumentFormat().read_chapters(path)

import pytest

from jarvia.books.book import PROTECTED_BOOK, UnreadableBook
from jarvia.books.formats.word import WordFormat

from .made_up_files import write_zip

_WORD = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def paragraph(text, style=None):
    style_part = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{style_part}<w:r><w:t>{text}</w:t></w:r></w:p>"


@pytest.fixture
def report(tmp_path):
    body = "".join(
        [
            paragraph("A word first."),
            paragraph("The Start", style="Ueberschrift1"),
            paragraph("It began."),
            paragraph("A detail", style="Heading3"),
            paragraph("More."),
            paragraph("The End", style="Heading2"),
            paragraph("It ended."),
        ]
    )
    # The style ids are in the language of the writer. The names are always English.
    styles = (
        f"<w:styles {_WORD}>"
        '<w:style w:styleId="Ueberschrift1"><w:name w:val="heading 1"/></w:style>'
        '<w:style w:styleId="Heading2"><w:name w:val="heading 2"/></w:style>'
        '<w:style w:styleId="Heading3"><w:name w:val="heading 3"/></w:style>'
        "</w:styles>"
    )
    core = (
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
        'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:title>A Made-Up Report</dc:title><dc:creator>Ada Example</dc:creator>"
        "</cp:coreProperties>"
    )
    return write_zip(
        tmp_path / "report.docx",
        {
            "word/document.xml": f"<w:document {_WORD}><w:body>{body}</w:body></w:document>",
            "word/styles.xml": styles,
            "docProps/core.xml": core,
        },
    )


def test_reads_title_and_author(report):
    details = WordFormat().read_details(report)

    assert (details.title, details.author) == ("A Made-Up Report", "Ada Example")


def test_heading_styles_of_level_one_and_two_start_chapters(report):
    before, start, end = WordFormat().read_chapters(report)

    assert before.sentences() == ["A word first."]
    assert (start.title, start.sentences()) == (
        "The Start",
        ["The Start", "It began.", "A detail", "More."],
    )
    assert (end.title, end.sentences()) == ("The End", ["The End", "It ended."])


def test_the_text_of_a_text_box_is_read_once(tmp_path):
    box = f"<w:txbxContent>{paragraph('In the box.')}</w:txbxContent>"
    body = (
        "<w:p><w:r><w:t>Around the box.</w:t></w:r><w:r><mc:AlternateContent>"
        f'<mc:Choice Requires="wps">{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback>'
        f"</mc:AlternateContent></w:r></w:p>{paragraph('After it.')}"
    )
    compatibility = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
    document = f"<w:document {_WORD} {compatibility}><w:body>{body}</w:body></w:document>"
    path = write_zip(tmp_path / "box.docx", {"word/document.xml": document})

    (chapter,) = WordFormat().read_chapters(path)

    assert chapter.sentences() == ["Around the box.", "In the box.", "After it."]


def test_a_word_file_with_a_password_is_copy_protected(tmp_path):
    path = tmp_path / "locked.docx"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100)

    assert WordFormat().read_details(path).title == "locked"
    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        WordFormat().read_chapters(path)

import zipfile

import pytest

from jarvia.books.book import PROTECTED_BOOK, UnreadableBook
from jarvia.books.formats.epub import EpubFormat

from ..conftest import Page


@pytest.fixture
def voyage(made_up_epub, tmp_path):
    epub = made_up_epub(
        pages=[
            Page("cover.xhtml", "<p>Cover</p>", linear=False),
            Page("copyright.xhtml", "<p>Copyright 2020 Nobody.</p>"),
            Page("contents.xhtml", "<p>One. Two.</p>", body_type="toc"),
            Page(
                "one.xhtml",
                "<p>It was a <em>dark</em> night.<sup>1</sup> The ship\nsailed on-\n"
                'ward. <a epub:type="noteref" href="#n1">2</a>Dr. Example slept.</p>'
                '<span epub:type="pagebreak" title="7">7</span>'
                "<p>Then morning came.</p>"
                '<aside epub:type="footnote" id="n1"><p>A footnote.</p></aside>'
                "<script>alert('no')</script>",
                toc_title="The Night",
            ),
            Page("two.xhtml", "<h2>The Day</h2><p>The sun &amp; the sea.</p>"),
        ],
        guide={"copyright-page": "copyright.xhtml"},
    )
    return epub.write(tmp_path / "voyage.epub")


def test_reads_title_and_author(voyage):
    details = EpubFormat().read_details(voyage)

    assert details.title == "The Made-Up Voyage"
    assert details.author == "Ada Example"


def test_reads_the_chapters_in_reading_order_without_front_matter(voyage):
    chapters = EpubFormat().read_chapters(voyage)

    assert [chapter.title for chapter in chapters] == ["The Night", "The Day"]


def test_the_text_of_a_chapter_is_clean_and_cut_into_sentences(voyage):
    night, day = EpubFormat().read_chapters(voyage)

    assert night.sentences() == [
        "It was a dark night.",
        "The ship sailed onward.",
        "Dr. Example slept.",
        "Then morning came.",
    ]
    assert day.sentences() == ["The Day", "The sun & the sea."]


def test_a_book_without_table_of_contents_takes_the_first_heading(made_up_epub, tmp_path):
    epub = made_up_epub(
        toc=None,
        pages=[
            Page("a.xhtml", "<h1>Arrival</h1><p>They came.</p>"),
            Page("b.xhtml", "<p>No heading here.</p>"),
        ],
    )
    path = epub.write(tmp_path / "plain.epub")

    chapters = EpubFormat().read_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Arrival", ""]
    assert chapters[1].sentences() == ["No heading here."]


def test_reads_the_table_of_contents_of_an_older_epub(made_up_epub, tmp_path):
    epub = made_up_epub(
        toc="ncx",
        pages=[Page("a.xhtml", "<p>Text.</p>", toc_title="From The NCX")],
    )

    chapters = EpubFormat().read_chapters(epub.write(tmp_path / "old.epub"))

    assert [chapter.title for chapter in chapters] == ["From The NCX"]


def test_a_missing_author_is_empty(made_up_epub, tmp_path):
    path = made_up_epub(author="", pages=[Page("a.xhtml", "<p>x</p>")]).write(tmp_path / "a.epub")

    assert EpubFormat().read_details(path).author == ""


@pytest.mark.parametrize(
    "files",
    [
        None,
        {"mimetype": "application/epub+zip"},
        {"META-INF/container.xml": "<container><rootfiles>"},
        {
            "META-INF/container.xml": (
                '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                '<rootfiles><rootfile full-path="missing.opf"/></rootfiles></container>'
            )
        },
    ],
)
def test_a_broken_epub_is_unreadable(files, tmp_path):
    path = tmp_path / "broken.epub"
    if files is None:
        path.write_text("not a zip file")
    else:
        with zipfile.ZipFile(path, "w") as epub:
            for name, content in files.items():
                epub.writestr(name, content)

    with pytest.raises(UnreadableBook):
        EpubFormat().read_details(path)


def test_an_epub_with_damaged_compressed_data_is_unreadable(tmp_path):
    path = tmp_path / "damaged.epub"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as epub:
        epub.writestr("META-INF/container.xml", "<container>" + "x" * 5000 + "</container>")
    content = bytearray(path.read_bytes())
    # The compressed data begins after the 30 bytes of the local header and the file name.
    start = 30 + len("META-INF/container.xml")
    content[start : start + 20] = b"\xff" * 20
    path.write_bytes(bytes(content))

    with pytest.raises(UnreadableBook):
        EpubFormat().read_details(path)


def encryption_file(algorithm):
    return (
        '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
        f'<enc:EncryptionMethod Algorithm="{algorithm}"/></enc:EncryptedData></encryption>'
    )


def test_a_book_with_copy_protection_is_listed_but_not_read(made_up_epub, tmp_path):
    path = made_up_epub(pages=[Page("a.xhtml", "<p>Scrambled.</p>")]).write(tmp_path / "x.epub")
    with zipfile.ZipFile(path, "a") as epub:
        aes = "http://www.w3.org/2001/04/xmlenc#aes128-cbc"
        epub.writestr("META-INF/encryption.xml", encryption_file(aes))

    assert EpubFormat().read_details(path).title == "The Made-Up Voyage"
    with pytest.raises(UnreadableBook, match=PROTECTED_BOOK):
        EpubFormat().read_chapters(path)


def test_a_book_with_only_scrambled_fonts_is_read(made_up_epub, tmp_path):
    path = made_up_epub(pages=[Page("a.xhtml", "<p>Plain.</p>")]).write(tmp_path / "x.epub")
    with zipfile.ZipFile(path, "a") as epub:
        font_scrambling = "http://www.idpf.org/2008/embedding"
        epub.writestr("META-INF/encryption.xml", encryption_file(font_scrambling))

    (chapter,) = EpubFormat().read_chapters(path)

    assert chapter.sentences() == ["Plain."]

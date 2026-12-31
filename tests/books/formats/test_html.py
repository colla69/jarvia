import pytest

from jarvia.books.formats.html import HtmlFormat

PAGE = """<!DOCTYPE html>
<html><head><title>The Made-Up Garden</title><meta name="author" content="Bea Sample">
<style>p { color: green; }</style></head>
<body>
<p>A word before the first heading.</p>
<h1>Spring</h1><p>The seeds were sown.</p><h3>A small part</h3><p>They grew.</p>
<h2>Summer</h2><p>The sun &amp; the rain.</p><script>alert("no")</script>
</body></html>
"""


def test_reads_title_and_author(tmp_path):
    path = tmp_path / "garden.html"
    path.write_text(PAGE)

    details = HtmlFormat().read_details(path)

    assert (details.title, details.author) == ("The Made-Up Garden", "Bea Sample")


def test_h1_and_h2_start_chapters(tmp_path):
    path = tmp_path / "garden.htm"
    path.write_text(PAGE)

    before, spring, summer = HtmlFormat().read_chapters(path)

    assert before.title == ""
    assert spring.title == "Spring"
    assert spring.sentences() == ["Spring", "The seeds were sown.", "A small part", "They grew."]
    assert (summer.title, summer.sentences()) == ("Summer", ["Summer", "The sun & the rain."])


CAFE = '<title>Café</title><meta name="author" content="Zoë Example"><p>The “Café”.</p>'


@pytest.mark.parametrize(
    ("declaration", "encoding"),
    [
        ('<meta charset="windows-1252">', "cp1252"),
        ('<meta http-equiv="content-type" content="text/html; charset=iso-8859-1">', "cp1252"),
        ('<?xml version="1.0" encoding="utf-8"?>', "utf-8"),
        ('<meta charset="utf-16">', "utf-8"),
        ('<meta charset="made-up">', "utf-8"),
        ("", "utf-8"),
        ("", "cp1252"),
    ],
)
def test_accented_letters_are_kept(tmp_path, declaration, encoding):
    path = tmp_path / "cafe.html"
    path.write_bytes((declaration + CAFE).encode(encoding))

    details = HtmlFormat().read_details(path)
    (chapter,) = HtmlFormat().read_chapters(path)

    assert (details.title, details.author) == ("Café", "Zoë Example")
    assert "The “Café”." in chapter.paragraphs[-1]


def test_a_page_in_another_alphabet_uses_the_charset_that_it_declares(tmp_path):
    path = tmp_path / "forest.html"
    path.write_bytes('<meta charset="windows-1251"><title>Лес</title>'.encode("cp1251"))

    assert HtmlFormat().read_details(path).title == "Лес"


def test_a_page_without_title_takes_the_file_name(tmp_path):
    path = tmp_path / "Plain Page.xhtml"
    path.write_text("<p>Only text.</p>")

    assert HtmlFormat().read_details(path).title == "Plain Page"

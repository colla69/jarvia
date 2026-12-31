from jarvia.books.formats.plain_text import PlainTextFormat

BOOK_TEXT = """\
Title: A Made-Up Tale
Author: Bea Sample

CHAPTER I.

It was a long and wind-
ing road. Dr. Sample walked
it every day.

12

She never stopped.

Chapter 2: The Return

Home again[3].
"""


def test_the_title_is_the_file_name_and_the_author_comes_from_its_line(tmp_path):
    path = tmp_path / "A Made-Up Tale.txt"
    path.write_text(BOOK_TEXT)

    details = PlainTextFormat().read_details(path)

    assert details.title == "A Made-Up Tale"
    assert details.author == "Bea Sample"


def test_a_heading_line_starts_a_chapter(tmp_path):
    path = tmp_path / "tale.txt"
    path.write_text(BOOK_TEXT)

    beginning, first, second = PlainTextFormat().read_chapters(path)

    assert beginning.title == ""
    assert first.title == "CHAPTER I."
    assert second.title == "Chapter 2: The Return"
    assert first.sentences() == [
        "It was a long and winding road.",
        "Dr. Sample walked it every day.",
        "She never stopped.",
    ]
    assert second.sentences() == ["Home again."]


def test_a_text_without_heading_is_one_chapter(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("Just one line.\n")

    chapters = PlainTextFormat().read_chapters(path)

    assert [chapter.sentences() for chapter in chapters] == [["Just one line."]]
    assert PlainTextFormat().read_details(path).author == ""


def test_a_text_that_is_not_utf8_is_still_read(tmp_path):
    path = tmp_path / "old.txt"
    path.write_bytes("Caf\xe9 au lait.".encode("latin-1"))

    (chapter,) = PlainTextFormat().read_chapters(path)

    assert chapter.sentences() == ["Café au lait."]


MARKDOWN = """\
# The Made-Up Notes

Some *intro* text with a [link](https://example.invalid) and `code`.

![a picture](picture.png)

## First Part

- An **item** of a list.
> A quote_like line.

```
print("never read aloud")
```

### A smaller heading

Under_score_name stays.

---

## Second Part
Text right after the heading.
"""


def test_markdown_marks_are_removed_and_its_headings_are_chapters(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text(MARKDOWN)

    notes, first, second = PlainTextFormat().read_chapters(path)

    assert notes.title == "The Made-Up Notes"
    assert notes.sentences() == ["Some intro text with a link and code."]
    assert first.title == "First Part"
    assert first.sentences() == [
        "An item of a list.",
        "A quote_like line.",
        "A smaller heading",
        "Under_score_name stays.",
    ]
    assert (second.title, second.sentences()) == ("Second Part", ["Text right after the heading."])


def test_a_text_file_ending_in_text_is_read_like_txt(tmp_path):
    path = tmp_path / "tale.text"
    path.write_text(BOOK_TEXT)

    assert len(PlainTextFormat().read_chapters(path)) == 3

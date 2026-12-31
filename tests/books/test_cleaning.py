import pytest

from jarvia.books.book import clean_for_speech


@pytest.mark.parametrize(
    ("text", "cleaned"),
    [
        ("a   long\n\t line", "a long line"),
        ("the end of a hyphen-\nated word", "the end of a hyphenated word"),
        ("a well-known word", "a well-known word"),
        ("Sample-\nCity", "Sample-City"),
        ("a footnote[12] here", "a footnote here"),
        ("a starred note[*] here", "a starred note here"),
        ("  ", ""),
    ],
)
def test_text_is_cleaned_for_speech(text, cleaned):
    assert clean_for_speech(text) == cleaned

import pytest

from jarvia.books.numbers import number_in


@pytest.mark.parametrize(
    ("word", "number"),
    [
        ("7", 7),
        ("120", 120),
        ("one", 1),
        ("Twelve", 12),
        ("twenty", 20),
        ("I", 1),
        ("IX", 9),
        ("XIV", 14),
        ("some", None),
        ("", None),
    ],
)
def test_understands_digits_words_and_roman_numbers(word, number):
    assert number_in(word) == number

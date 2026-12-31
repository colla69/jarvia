import pytest

from jarvia.books.sentences import sentences_in


def test_a_paragraph_is_cut_after_each_sentence():
    assert sentences_in("It rained. Did it stop? No! It went on.") == [
        "It rained.",
        "Did it stop?",
        "No!",
        "It went on.",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Dr. Example came at noon.",
        "Mrs. Example and Mr. Sample left early.",
        "Bring a tool, e.g. a hammer.",
        "Use a fruit, i.e. an apple.",
        "A. B. Sample wrote it.",
        "It cost 3.5 coins.",
        "He said no. and stopped.",
    ],
)
def test_an_abbreviation_does_not_end_a_sentence(text):
    assert sentences_in(text) == [text]


@pytest.mark.parametrize(
    ("text", "sentences"),
    [
        ('"No." He shook his head.', ['"No."', "He shook his head."]),
        ("No. 5 is here.", ["No. 5 is here."]),
        ("Then said I. He left.", ["Then said I.", "He left."]),
    ],
)
def test_a_word_that_looks_like_an_abbreviation_can_still_end_a_sentence(text, sentences):
    assert sentences_in(text) == sentences


def test_a_quote_after_the_full_stop_stays_with_its_sentence():
    assert sentences_in('"Go home." She went.') == ['"Go home."', "She went."]


def test_a_sentence_without_a_full_stop_is_kept():
    assert sentences_in("One. And the last one") == ["One.", "And the last one"]


def test_empty_text_has_no_sentences():
    assert sentences_in("   ") == []

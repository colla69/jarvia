import pytest

from jarvia.voice.clauses import split_into_clauses

LONG_SENTENCE = (
    "First we look at the whole plan, then we pick the parts we need, "
    "and after that we build the first one."
)


def test_a_short_sentence_is_one_clause():
    sentence = "This is short, and it stays in one piece."

    assert split_into_clauses(sentence) == [sentence]


def test_a_long_sentence_is_cut_after_commas():
    assert split_into_clauses(LONG_SENTENCE) == [
        "First we look at the whole plan,",
        "then we pick the parts we need,",
        "and after that we build the first one.",
    ]


def test_a_short_clause_joins_its_neighbour():
    sentence = "Well, as it turns out, the plan we made last week works better than we thought; yes."

    assert split_into_clauses(sentence) == [
        "Well, as it turns out, the plan we made last week works better than we thought; yes.",
    ]


def test_a_short_clause_in_the_middle_joins_the_clause_after_it():
    sentence = "The first part of this sentence is long, short bit, and the last part is long too."

    assert split_into_clauses(sentence) == [
        "The first part of this sentence is long,",
        "short bit, and the last part is long too.",
    ]


def test_a_comma_in_a_number_cuts_nothing():
    sentence = "The list has 1,000 entries and 2,500 more are on the way from the other team soon."

    assert split_into_clauses(sentence) == [sentence]


def test_a_sentence_without_a_mark_is_one_clause_however_long():
    sentence = "word " * 40

    assert split_into_clauses(sentence) == [sentence]


@pytest.mark.parametrize(
    "sentence",
    [
        LONG_SENTENCE,
        "Well, as it turns out, the plan we made last week works better than we thought; yes.",
        "Look: one, two, three, four, five, six, seven, eight, nine, ten, eleven, twelve.",
        "The first part of this sentence is long,  with two spaces after the comma, see?",
    ],
)
def test_the_clauses_joined_are_the_sentence(sentence):
    assert " ".join(split_into_clauses(sentence)) == sentence

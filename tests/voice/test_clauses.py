import pytest

from jarvia.voice.clauses import split_into_clauses

LONG_SENTENCE = (
    "First we look at the whole plan, then we pick the parts we need, "
    "and after that we build the first one."
)


def test_a_short_sentence_is_one_clause():
    sentence = "Short, and it stays so."

    assert split_into_clauses(sentence) == [sentence]


def test_a_sentence_of_more_than_30_characters_is_cut_after_12():
    assert split_into_clauses("Yes, I know, the plan works well today.") == [
        "Yes, I know,",
        "the plan works well today.",
    ]


def test_a_long_sentence_is_cut_after_commas():
    assert split_into_clauses(LONG_SENTENCE) == [
        "First we look at the whole plan,",
        "then we pick the parts we need,",
        "and after that we build the first one.",
    ]


SHORT_START_AND_END = (
    "Well, as it turns out, the plan we made last week works better than we thought; yes."
)


def test_a_short_clause_joins_its_neighbour():
    assert split_into_clauses(SHORT_START_AND_END) == [
        "Well, as it turns out,",
        "the plan we made last week works better than we thought; yes.",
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
        SHORT_START_AND_END,
        "Look: one, two, three, four, five, six, seven, eight, nine, ten, eleven, twelve.",
        "The first part of this sentence is long,  with two spaces after the comma, see?",
    ],
)
def test_the_clauses_joined_are_the_sentence(sentence):
    assert " ".join(split_into_clauses(sentence)) == sentence

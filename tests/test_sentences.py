import pytest

from jarvia.sentences import split_into_sentences


def test_joins_pieces_into_sentences():
    pieces = ["The bu", "ild is do", "ne. All te", "sts pass."]

    assert list(split_into_sentences(pieces)) == ["The build is done.", "All tests pass."]


def test_yields_a_sentence_before_it_reads_the_next_piece():
    pieces = iter(["First one. ", "Second one."])

    assert next(split_into_sentences(pieces)) == "First one."
    assert next(pieces) == "Second one."


@pytest.mark.parametrize("end_mark", [".", "!", "?"])
@pytest.mark.parametrize("whitespace", [" ", "\n", "\t"])
def test_ends_a_sentence_at_an_end_mark_before_whitespace(end_mark, whitespace):
    pieces = [f"One{end_mark}{whitespace}Two"]

    assert list(split_into_sentences(pieces)) == [f"One{end_mark}", "Two"]


def test_recognises_the_end_when_the_whitespace_comes_in_the_next_piece():
    assert list(split_into_sentences(["One.", " Two."])) == ["One.", "Two."]


@pytest.mark.parametrize("pieces", [["It took 3.5 seconds."], ["It took 3.", "5 seconds."]])
def test_a_dot_between_digits_does_not_end_a_sentence(pieces):
    assert list(split_into_sentences(pieces)) == ["It took 3.5 seconds."]


def test_an_end_mark_inside_a_word_does_not_end_a_sentence():
    assert list(split_into_sentences(["Open main.py now!"])) == ["Open main.py now!"]


def test_yields_what_is_left_when_the_pieces_end():
    assert list(split_into_sentences(["Done. No end mark"])) == ["Done.", "No end mark"]


def test_strips_whitespace_around_each_sentence():
    assert list(split_into_sentences(["  One. \n\n", "  Two  "])) == ["One.", "Two"]


@pytest.mark.parametrize("pieces", [[], [""], [" ", "\n"], ["", "  ", ""]])
def test_never_yields_an_empty_sentence(pieces):
    assert list(split_into_sentences(pieces)) == []

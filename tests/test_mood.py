import pytest

from jarvia.mood import Mood, split_mood, without_moods


@pytest.mark.parametrize(
    ("sentence", "mood"),
    [
        ("[light] That went well, for once.", Mood.LIGHT),
        ("[grave] The build broke.", Mood.GRAVE),
        ("[urgent] The disk is almost full.", Mood.URGENT),
    ],
)
def test_each_mark_gives_its_mood_and_leaves_the_sentence(sentence, mood):
    assert split_mood(sentence) == (mood, sentence.split("] ", 1)[1])


def test_a_sentence_without_a_mark_is_plain():
    assert split_mood("The tests pass.") == (Mood.PLAIN, "The tests pass.")


def test_an_unknown_mark_stays_in_the_text():
    assert split_mood("[happy] The tests pass.") == (Mood.PLAIN, "[happy] The tests pass.")


def test_a_markdown_link_named_like_a_mood_stays():
    sentence = "[light](https://example.org) is the name of the page."

    assert split_mood(sentence) == (Mood.PLAIN, sentence)


def test_a_mark_without_text_leaves_an_empty_sentence():
    assert split_mood("[grave]") == (Mood.GRAVE, "")


def test_without_moods_removes_each_mark_of_a_text():
    text = "[grave] The build broke. It is the third time. [light] A record, sir."

    assert without_moods(text) == "The build broke. It is the third time. A record, sir."


def test_without_moods_keeps_a_link_and_an_unknown_mark():
    text = "See [grave](https://example.org). [happy] Fine."

    assert without_moods(text) == text

import pytest

from fakes import FakeClock
from jarvia.attention import Attention


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def attention(clock):
    return Attention(["jarvia", "jarvis", "java"], window_seconds=20, clock=clock)


@pytest.mark.parametrize(
    "utterance",
    [
        "Jarvia, run the tests",
        "run the tests, Jarvia",
        "hey jarvia run the tests",
        "Hey, Jarvia! run the tests",
        "OK Jarvia, run the tests",
        "Okay, JARVIS: run the tests",
        "Java... run the tests",
        "run the tests, Jarvia!",
        "run, Jarvia, the tests",
        "  Jarvia — run the tests",
        "Jarvia! Jarvia, run the tests",
        "Hey Jarvia, hey Jarvia, run the tests",
    ],
)
def test_an_addressed_utterance_loses_the_name_and_what_surrounds_it(attention, utterance):
    assert attention.meant_for_me(utterance) == "run the tests"


@pytest.mark.parametrize(
    "utterance",
    ["Jarvia", " jarvia? ", "Hey, Jarvia!", "Jarvia, Jarvia!", "Jarvia! Hey Jarvis!"],
)
def test_only_the_name_returns_the_empty_text(attention, utterance):
    assert attention.meant_for_me(utterance) == ""


@pytest.mark.parametrize(
    "utterance",
    ["run the tests", "jarviator", "xjarvia", "Jarvia's tests failed", "", "hey"],
)
def test_an_utterance_without_the_name_as_a_whole_word_is_not_for_jarvia(attention, utterance):
    assert attention.meant_for_me(utterance) is None


@pytest.mark.parametrize(
    ("utterance", "request_text"),
    [
        ("Jarvia, open the java project", "open the java project"),
        ("open the java project, Jarvia", "open the java project"),
        ("Jarvia, open the Jarvia project", "open the Jarvia project"),
        ("Is that okay, Jarvia?", "Is that okay"),
        ("Java tests are failing, Jarvia", "Java tests are failing"),
        ("Jarvia, Java tests are failing", "Java tests are failing"),
    ],
)
def test_words_that_do_not_call_jarvia_stay(attention, utterance, request_text):
    assert attention.meant_for_me(utterance) == request_text


def test_a_name_is_not_read_as_a_pattern():
    attention = Attention(["j.r"], window_seconds=20, clock=FakeClock())

    assert attention.meant_for_me("jar, stop") is None
    assert attention.meant_for_me("J.R, stop") == "stop"


@pytest.mark.parametrize("utterance", ["and the linter?", "Hey Jarvia, run the tests", "Jarvia"])
def test_right_after_an_answer_every_utterance_is_returned_unchanged(attention, clock, utterance):
    clock.now += 100
    attention.answered()
    clock.now += 19.9

    assert attention.meant_for_me(utterance) == utterance


def test_the_name_is_needed_again_when_the_window_is_over(attention, clock):
    attention.answered()
    clock.now += 20

    assert attention.meant_for_me("and the linter?") is None
    assert attention.meant_for_me("Jarvia, and the linter?") == "and the linter?"


def test_each_answer_starts_the_window_again(attention, clock):
    attention.answered()
    clock.now += 15
    attention.answered()
    clock.now += 15

    assert attention.meant_for_me("and the linter?") == "and the linter?"


def test_a_window_of_zero_seconds_never_opens(clock):
    attention = Attention(["jarvia"], window_seconds=0, clock=clock)
    attention.answered()

    assert attention.meant_for_me("and the linter?") is None


@pytest.mark.parametrize("names", [[], [""], ["jarvia", " "]])
def test_refuses_missing_and_empty_names(names):
    with pytest.raises(ValueError, match="name"):
        Attention(names, window_seconds=20)

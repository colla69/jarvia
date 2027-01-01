import pytest

from jarvia.confirmation import is_yes


@pytest.mark.parametrize(
    "utterance",
    [
        "yes",
        "Yes, please.",
        "yeah",
        "Yep!",
        "do it",
        "Go ahead, Jarvia.",
        "go on",
        "ok",
        "Okay.",
        "sure",
        "please do",
        "Confirmed.",
        "ja, bitte",
        "mach das",
        "Sì.",
        "sì",
        "si",
        "vai",
    ],
)
def test_a_yes(utterance):
    assert is_yes(utterance)


@pytest.mark.parametrize(
    "utterance",
    [
        "",
        "...",
        "no",
        "yes, but do not remove the second one",
        "yes, no, wait",
        "ok stop",
        "yes, don't",
        "yes, don’t",
        "ja, aber nicht jetzt",
        "sì, non farlo",
        "nein",
        "what would that remove?",
        "do that later",
        "go",
        "yesterday",
        "I said yes",
        "please",
    ],
)
def test_anything_else_is_no_yes(utterance):
    assert not is_yes(utterance)

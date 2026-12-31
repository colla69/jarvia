import pytest

from jarvia.voice.heard_text import clean_heard_text


@pytest.mark.parametrize(
    "invented",
    [
        "",
        "  \n",
        "[BLANK_AUDIO]",
        " [BLANK_AUDIO] [Music]\n",
        "(wind blowing)",
        "(coughs) [BLANK_AUDIO]",
        "♪",
        "♪♪ ♫",
        "♪ la la la ♪",
    ],
)
def test_what_whisper_invents_on_noise_is_empty_after_any_length(invented):
    assert clean_heard_text(invented, sound_seconds=20) == ""


@pytest.mark.parametrize("invented", ["you", " You.", "Thank you.", "thank you", "Thank you!"])
def test_a_lone_politeness_is_invented_only_after_very_short_sound(invented):
    shortest_utterance_seconds = 1.4
    assert clean_heard_text(invented, sound_seconds=shortest_utterance_seconds) == ""
    assert clean_heard_text(invented, sound_seconds=3) == invented.strip()


@pytest.mark.parametrize(
    "spoken",
    [
        "Open the session (the second one).",
        "[sic] is a word",
        "Thank you, that is all.",
        "Are you there?",
        "Yes.",
    ],
)
def test_real_speech_stays(spoken):
    assert clean_heard_text(f"  {spoken}\n", sound_seconds=1.4) == spoken

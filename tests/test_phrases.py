import pytest

from jarvia.conversation import FAILED_ANSWERS
from jarvia.desk.headset import NEW_SOUND_SETTINGS_NOTES
from jarvia.phrases import ACKNOWLEDGEMENTS, varied
from jarvia.start_line import BACK_LINES
from jarvia.update.watcher import UPDATING_LINES
from jarvia.voice.patient_source import HEARING_BACK_NOTES
from jarvia.voice.silence_watch import MICROPHONE_SOUND_BACK_LINES


def take_first(wordings):
    return wordings[0]


def test_two_calls_in_a_row_never_give_the_same_wording():
    wordings = ("Made-up one.", "Made-up two.", "Made-up three.")

    assert varied(wordings, take_first) == "Made-up one."
    assert varied(wordings, take_first) == "Made-up two."


def test_real_randomness_never_repeats_a_wording_twice_in_a_row():
    wordings = ("Alpha.", "Beta.", "Gamma.")

    picks = [varied(wordings) for _ in range(50)]

    assert all(first != second for first, second in zip(picks, picks[1:], strict=False))


def test_a_list_with_one_wording_gives_it_every_time():
    wordings = ("Only this.",)

    assert [varied(wordings, take_first) for _ in range(3)] == ["Only this."] * 3


def test_an_empty_list_is_refused():
    with pytest.raises(ValueError):
        varied(())


def test_two_lists_do_not_disturb_each_other():
    first_list = ("First A.", "First B.")
    second_list = ("Second A.", "Second B.")

    assert varied(first_list, take_first) == "First A."
    assert varied(second_list, take_first) == "Second A."
    assert varied(first_list, take_first) == "First B."
    assert varied(second_list, take_first) == "Second B."


@pytest.mark.parametrize(
    "wordings",
    [
        ACKNOWLEDGEMENTS,
        FAILED_ANSWERS,
        HEARING_BACK_NOTES,
        NEW_SOUND_SETTINGS_NOTES,
        UPDATING_LINES,
        MICROPHONE_SOUND_BACK_LINES,
        BACK_LINES,
    ],
    ids=[
        "acknowledgements",
        "failed answers",
        "hearing back",
        "new sound settings",
        "updating",
        "microphone sound back",
        "back after a start",
    ],
)
def test_each_standard_line_has_at_least_three_different_wordings(wordings):
    assert len(wordings) >= 3
    assert len(set(wordings)) == len(wordings)


def test_every_acknowledgement_names_the_owner():
    assert all("{address}" in wording for wording in ACKNOWLEDGEMENTS)

import logging

import pytest

from fakes import FakeBrain, FakeListener, FakeSpeaker
from jarvia.conversation import run_conversation

APOLOGY = "Something went wrong. I could not get an answer."


def test_speaks_each_sentence_of_each_answer_in_order_until_the_input_ends():
    brain = FakeBrain([["It is done. Tests", " pass."], ["You are welcome."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["How is the build?", "Thanks"]), brain, speaker)

    assert brain.questions == ["How is the build?", "Thanks"]
    assert speaker.spoken == ["It is done.", "Tests pass.", "You are welcome."]


def test_returns_without_asking_when_there_is_no_input():
    brain = FakeBrain([])
    speaker = FakeSpeaker()

    run_conversation(FakeListener([]), brain, speaker)

    assert brain.questions == []
    assert speaker.spoken == []


def test_skips_empty_utterances_without_asking_the_brain():
    brain = FakeBrain([["Hello."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["", " \n\t", "Hi"]), brain, speaker)

    assert brain.questions == ["Hi"]
    assert speaker.spoken == ["Hello."]


def test_speaks_the_first_sentence_before_the_brain_yields_the_second():
    speaker = FakeSpeaker()
    brain = FakeBrain([["First one. ", "Second one."]], speaker)

    run_conversation(FakeListener(["Tell me"]), brain, speaker)

    assert brain.spoken_before_each_piece == [[], ["First one."]]
    assert speaker.spoken == ["First one.", "Second one."]


def test_apologises_logs_and_goes_on_when_the_brain_fails(caplog):
    failure = RuntimeError("made-up failure")
    brain = FakeBrain([["First one. ", "Unfinis", failure], ["Back again."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Tell me", "And now?"]), brain, speaker)

    assert speaker.spoken == ["First one.", APOLOGY, "Back again."]
    [record] = caplog.records
    assert record.levelno == logging.ERROR
    assert record.exc_info[1] is failure


def test_apologises_when_the_brain_fails_before_it_returns_an_iterator():
    class BrainThatCannotStart:
        def ask(self, text):
            raise RuntimeError("made-up failure")

    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Tell me"]), BrainThatCannotStart(), speaker)

    assert speaker.spoken == [APOLOGY]


def test_a_broken_speaker_is_not_reported_as_a_failed_answer():
    class BrokenSpeaker:
        def say(self, text):
            raise OSError("made-up speaker failure")

    with pytest.raises(OSError, match="made-up speaker failure"):
        run_conversation(FakeListener(["Tell me"]), FakeBrain([["Hello."]]), BrokenSpeaker())

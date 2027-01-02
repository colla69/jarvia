import logging
import threading
import time

import pytest

from fakes import FakeBrain, FakeClock, FakeListener, FakeSpeaker
from jarvia.attention import Attention
from jarvia.conversation import FAILED_ANSWERS, run_conversation
from jarvia.mood import Mood

# Stands for any wording of the apology, which varies.
APOLOGY = "<apology>"


def with_apologies_named(spoken):
    return [APOLOGY if line in FAILED_ANSWERS else line for line in spoken]


def test_with_attention_only_addressed_utterances_reach_the_brain_without_the_name():
    brain = FakeBrain([["They pass."]])
    speaker = FakeSpeaker()
    listener = FakeListener(["what is on television", "Jarvia, run the tests"])

    run_conversation(listener, brain, speaker, attention=Attention(["jarvia"], 20, FakeClock()))

    assert brain.questions == ["run the tests"]
    assert speaker.spoken == ["They pass."]


def test_only_the_name_gets_a_short_reply_and_the_next_utterance_needs_no_name():
    brain = FakeBrain([["They pass."]])
    speaker = FakeSpeaker()
    listener = FakeListener(["Jarvia?", "run the tests"])

    run_conversation(listener, brain, speaker, attention=Attention(["jarvia"], 20, FakeClock()))

    assert brain.questions == ["run the tests"]
    assert speaker.spoken == ["Yes?", "They pass."]


def test_the_window_for_a_follow_up_starts_after_the_last_sentence():
    clock = FakeClock()

    class SlowSpeaker(FakeSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            clock.now += 15

    brain = FakeBrain([["First one. Second one."], ["Clean."]])
    listener = FakeListener(["Jarvia, run the tests", "and the linter?"])

    run_conversation(listener, brain, SlowSpeaker(), attention=Attention(["jarvia"], 20, clock))

    assert brain.questions == ["run the tests", "and the linter?"]


def test_without_attention_the_brain_gets_the_raw_utterance():
    brain = FakeBrain([["They pass."]])

    run_conversation(FakeListener(["Jarvia, run the tests"]), brain, FakeSpeaker())

    assert brain.questions == ["Jarvia, run the tests"]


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
    first_spoken = threading.Event()

    class SignallingSpeaker(FakeSpeaker):
        def say(self, text, mood=Mood.PLAIN):
            super().say(text, mood)
            first_spoken.set()

    class BrainThatWaitsForTheFirstSentence:
        def ask(self, text):
            yield "First one. "
            assert first_spoken.wait(timeout=5)
            yield "Second one."

    speaker = SignallingSpeaker()

    run_conversation(FakeListener(["Tell me"]), BrainThatWaitsForTheFirstSentence(), speaker)

    assert speaker.spoken == ["First one.", "Second one."]


class PreparingSpeaker(FakeSpeaker):
    """Notes what it prepares. With `hold_first`, the first `say` waits for `release`."""

    def __init__(self, hold_first=False):
        super().__init__()
        self.prepared = []
        self.prepared_before_each_say = []
        self._hold_first = hold_first
        self._released = threading.Event()

    def prepare(self, text, mood):
        self.prepared.append((text, mood))

    def say(self, text, mood=Mood.PLAIN):
        self.prepared_before_each_say.append(list(self.prepared))
        if self._hold_first and not self.spoken:
            self._released.wait(timeout=5)
        super().say(text, mood)

    def release(self):
        self._released.set()


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "the condition did not come true in time"
        time.sleep(0.01)


def test_each_sentence_is_prepared_before_it_is_said():
    speaker = PreparingSpeaker()
    brain = FakeBrain([["It worked. [grave] But the ", "tests broke."]])

    run_conversation(FakeListener(["Tell me"]), brain, speaker)

    assert speaker.spoken == ["It worked.", "But the tests broke."]
    assert speaker.prepared == [("It worked.", Mood.PLAIN), ("But the tests broke.", Mood.GRAVE)]
    assert ("It worked.", Mood.PLAIN) in speaker.prepared_before_each_say[0]


def test_the_next_sentences_are_prepared_while_the_first_one_is_said_at_most_three_ahead():
    speaker = PreparingSpeaker(hold_first=True)
    answer = [f"Sentence {number}. " for number in range(1, 9)]
    conversation = threading.Thread(
        target=run_conversation,
        args=(FakeListener(["Tell me"]), FakeBrain([answer]), speaker),
        daemon=True,
    )
    conversation.start()

    # The first one is being said, and three more are ready behind it.
    wait_until(lambda: len(speaker.prepared) == 4)
    time.sleep(0.2)
    assert len(speaker.prepared) == 4
    assert speaker.spoken == []
    speaker.release()
    conversation.join(timeout=5)

    assert speaker.spoken == [piece.strip() for piece in answer]
    assert len(speaker.prepared) == len(answer)


def test_a_brain_that_fails_in_the_middle_is_apologised_for_after_the_sentences_before_it():
    speaker = PreparingSpeaker()
    brain = FakeBrain([["First one. ", "Second one. ", "Unfinis", RuntimeError("made-up")]])

    run_conversation(FakeListener(["Tell me"]), brain, speaker)

    assert with_apologies_named(speaker.spoken) == ["First one.", "Second one.", APOLOGY]
    assert speaker.moods[-1] == Mood.GRAVE


def test_apologises_logs_and_goes_on_when_the_brain_fails(caplog):
    failure = RuntimeError("made-up failure")
    brain = FakeBrain([["First one. ", "Unfinis", failure], ["Back again."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Tell me", "And now?"]), brain, speaker)

    assert with_apologies_named(speaker.spoken) == ["First one.", APOLOGY, "Back again."]
    [record] = caplog.records
    assert record.levelno == logging.ERROR
    assert record.exc_info[1] is failure


def test_apologises_when_the_brain_fails_before_it_returns_an_iterator():
    class BrainThatCannotStart:
        def ask(self, text):
            raise RuntimeError("made-up failure")

    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Tell me"]), BrainThatCannotStart(), speaker)

    assert with_apologies_named(speaker.spoken) == [APOLOGY]


def test_a_broken_speaker_is_not_reported_as_a_failed_answer():
    class BrokenSpeaker:
        def say(self, text, mood=None):
            raise OSError("made-up speaker failure")

    with pytest.raises(OSError, match="made-up speaker failure"):
        run_conversation(FakeListener(["Tell me"]), FakeBrain([["Hello."]]), BrokenSpeaker())


class WaitingBrain:
    """Starts to answer only when `may_answer` is set."""

    def __init__(self, answer):
        self.may_answer = threading.Event()
        self._answers = FakeBrain([answer])

    def ask(self, text):
        assert self.may_answer.wait(5)
        yield from self._answers.ask(text)


class ReleasingSpeaker(FakeSpeaker):
    """Lets the waiting brain answer as soon as anything was spoken."""

    def __init__(self, brain):
        super().__init__()
        self._brain = brain

    def say(self, text, mood=None):
        super().say(text)
        self._brain.may_answer.set()


def test_a_slow_answer_is_acknowledged_once_before_its_first_sentence():
    brain = WaitingBrain(["It is done. Tests", " pass."])
    speaker = ReleasingSpeaker(brain)

    run_conversation(
        FakeListener(["How is the build?"]),
        brain,
        speaker,
        acknowledge_after=0.02,
        acknowledgement=lambda: "Hold on.",
    )

    assert speaker.spoken == ["Hold on.", "It is done.", "Tests pass."]


def test_the_acknowledgement_is_asked_for_a_wording_each_time_it_is_spoken():
    wordings = iter(["Hold on.", "Wait."])

    class BrainThatWaitsEachTime:
        def __init__(self):
            self.may_answer = threading.Event()

        def ask(self, text):
            assert self.may_answer.wait(5)
            self.may_answer.clear()
            yield "Done."

    class SpeakerThatReleasesOnAcknowledgement(FakeSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            if text != "Done.":
                brain.may_answer.set()

    brain = BrainThatWaitsEachTime()
    speaker = SpeakerThatReleasesOnAcknowledgement()

    run_conversation(
        FakeListener(["First", "Second"]),
        brain,
        speaker,
        acknowledge_after=0.02,
        acknowledgement=lambda: next(wordings),
    )

    assert speaker.spoken == ["Hold on.", "Done.", "Wait.", "Done."]


def test_the_acknowledgement_has_a_default_text():
    brain = WaitingBrain(["Done."])
    speaker = ReleasingSpeaker(brain)

    run_conversation(FakeListener(["Tell me"]), brain, speaker, acknowledge_after=0.02)

    assert speaker.spoken == ["One moment.", "Done."]


def test_a_fast_answer_is_not_acknowledged():
    speaker = FakeSpeaker()

    run_conversation(
        FakeListener(["Tell me"]), FakeBrain([["Done."]]), speaker, acknowledge_after=5
    )

    assert speaker.spoken == ["Done."]


def test_the_brain_is_read_in_its_own_thread_so_the_voice_can_read_ahead():
    answering_threads = []

    class ThreadRecordingBrain:
        def ask(self, text):
            answering_threads.append(threading.current_thread())
            yield "Done."

    speaker = FakeSpeaker()
    run_conversation(FakeListener(["Tell me"]), ThreadRecordingBrain(), speaker)

    assert answering_threads != [threading.current_thread()]
    assert speaker.spoken == ["Done."]


def test_apologises_when_the_brain_fails_after_the_acknowledgement(caplog):
    failure = RuntimeError("made-up failure")
    brain = WaitingBrain([failure])
    speaker = ReleasingSpeaker(brain)

    run_conversation(FakeListener(["Tell me"]), brain, speaker, acknowledge_after=0.02)

    assert with_apologies_named(speaker.spoken) == ["One moment.", APOLOGY]
    [record] = caplog.records
    assert record.exc_info[1] is failure


def test_a_speaker_that_breaks_on_the_acknowledgement_is_not_a_failed_answer(caplog):
    brain = WaitingBrain(["Done."])

    class BrokenSpeaker:
        def say(self, text, mood=None):
            brain.may_answer.set()
            raise OSError("made-up speaker failure")

    with pytest.raises(OSError, match="made-up speaker failure"):
        run_conversation(FakeListener(["Tell me"]), brain, BrokenSpeaker(), acknowledge_after=0.02)

    assert caplog.records == []


class LockWatchingSpeaker(FakeSpeaker):
    """Notes for each thing it says whether the lock was held."""

    def __init__(self, speaking):
        super().__init__()
        self._speaking = speaking
        self.lock_was_held = []

    def say(self, text, mood=None):
        super().say(text)
        self.lock_was_held.append(self._speaking.locked())


def test_the_lock_is_held_from_the_first_sentence_to_the_last():
    speaking = threading.Lock()
    held_before_each_piece = []

    class LockWatchingBrain:
        def ask(self, text):
            for piece in ["First one. ", "Second one. ", "Third one."]:
                held_before_each_piece.append(speaking.locked())
                yield piece

    speaker = LockWatchingSpeaker(speaking)

    run_conversation(
        FakeListener(["One?", "Two?"]), LockWatchingBrain(), speaker, speaking=speaking
    )

    # The brain is read ahead in its own thread, so only its first piece has a fixed order: it
    # comes before the lock is taken. The later pieces may come before or after the first say.
    assert held_before_each_piece[0] is False
    assert held_before_each_piece[3] is False
    assert speaker.lock_was_held == [True] * 6
    assert not speaking.locked()


def test_the_lock_is_held_from_the_acknowledgement_to_the_failure_message():
    speaking = threading.Lock()
    acknowledged = threading.Event()
    held_before_the_failure = []

    class SlowFailingBrain:
        def ask(self, text):
            assert acknowledged.wait(5)
            held_before_the_failure.append(speaking.locked())
            raise RuntimeError("made-up failure")

    class AcknowledgingSpeaker(LockWatchingSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            acknowledged.set()

    speaker = AcknowledgingSpeaker(speaking)

    run_conversation(
        FakeListener(["Tell me"]),
        SlowFailingBrain(),
        speaker,
        acknowledge_after=0.02,
        speaking=speaking,
    )

    assert with_apologies_named(speaker.spoken) == ["One moment.", APOLOGY]
    assert speaker.lock_was_held == [True, True]
    assert held_before_the_failure == [True]
    assert not speaking.locked()


def test_the_opening_is_asked_and_answered_before_the_first_utterance():
    speaker = FakeSpeaker()
    spoken_before_listening = []

    class WatchingListener(FakeListener):
        def next_utterance(self):
            spoken_before_listening.append(list(speaker.spoken))
            return super().next_utterance()

    brain = FakeBrain([["A new machine. What do I", " call you?"], ["Noted."]])

    run_conversation(WatchingListener(["Ada"]), brain, speaker, opening="Look around.")

    assert brain.questions == ["Look around.", "Ada"]
    assert spoken_before_listening[0] == ["A new machine.", "What do I call you?"]
    assert speaker.spoken[2:] == ["Noted."]


def test_neither_the_opening_nor_the_reply_to_it_needs_the_name():
    brain = FakeBrain([["What do I call you?"], ["Noted."]])
    attention = Attention(["jarvia"], 20, FakeClock())

    run_conversation(
        FakeListener(["Ada"]), brain, FakeSpeaker(), attention=attention, opening="Look around."
    )

    assert brain.questions == ["Look around.", "Ada"]


def test_a_slow_opening_is_acknowledged_and_holds_the_lock():
    speaking = threading.Lock()
    acknowledged = threading.Event()

    class SlowBrain:
        def ask(self, text):
            assert acknowledged.wait(5)
            yield "Done."

    class AcknowledgingSpeaker(LockWatchingSpeaker):
        def say(self, text, mood=None):
            super().say(text)
            acknowledged.set()

    speaker = AcknowledgingSpeaker(speaking)

    run_conversation(
        FakeListener([]),
        SlowBrain(),
        speaker,
        acknowledge_after=0.02,
        speaking=speaking,
        opening="Look around.",
    )

    assert speaker.spoken == ["One moment.", "Done."]
    assert speaker.lock_was_held == [True, True]
    assert not speaking.locked()


def test_the_conversation_goes_on_after_a_failed_opening():
    brain = FakeBrain([[RuntimeError("made-up failure")], ["Hello."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Hi"]), brain, speaker, opening="Look around.")

    assert with_apologies_named(speaker.spoken) == [APOLOGY, "Hello."]


class FakeReflex:
    """Handles only the given utterances, and keeps what it was offered."""

    def __init__(self, handled_utterances):
        self._handled_utterances = handled_utterances
        self.offered = []

    def handle(self, utterance):
        self.offered.append(utterance)
        return utterance in self._handled_utterances


def test_an_utterance_that_a_reflex_handles_does_not_reach_the_brain():
    brain = FakeBrain([["Hello."]])
    first, second = FakeReflex(["pause"]), FakeReflex(["pause", "stop"])

    run_conversation(
        FakeListener(["pause", "stop", "Hi"]),
        brain,
        FakeSpeaker(),
        reflexes=[first, second],
    )

    assert first.offered == ["pause", "stop", "Hi"]
    assert second.offered == ["stop", "Hi"]
    assert brain.questions == ["Hi"]


def test_a_reflex_gets_only_what_is_meant_for_jarvia_and_keeps_the_window_open():
    clock = FakeClock()

    class SlowReflex(FakeReflex):
        def handle(self, utterance):
            clock.now += 15
            return super().handle(utterance)

    reflex = SlowReflex(["pause", "go on"])

    run_conversation(
        FakeListener(["what is on television", "Jarvia, pause", "go on"]),
        FakeBrain([]),
        FakeSpeaker(),
        attention=Attention(["jarvia"], 10, clock),
        reflexes=[reflex],
    )

    assert reflex.offered == ["pause", "go on"]


def test_a_failing_reflex_is_logged_and_the_brain_gets_the_utterance(caplog):
    class BrokenReflex:
        def handle(self, utterance):
            raise RuntimeError("made-up failure")

    brain = FakeBrain([["Hello."]])

    run_conversation(FakeListener(["Hi"]), brain, FakeSpeaker(), reflexes=[BrokenReflex()])

    assert brain.questions == ["Hi"]
    assert [record.message for record in caplog.records] == ["reflex_failed"]


def test_a_broken_speaker_releases_the_lock():
    speaking = threading.Lock()

    class BrokenSpeaker:
        def say(self, text, mood=None):
            raise OSError("made-up speaker failure")

    with pytest.raises(OSError, match="made-up speaker failure"):
        run_conversation(
            FakeListener(["Tell me"]), FakeBrain([["Hello."]]), BrokenSpeaker(), speaking=speaking
        )

    assert not speaking.locked()


def test_a_mark_cut_in_two_between_pieces_reaches_the_speaker_as_a_mood():
    brain = FakeBrain([["It worked. [gr", "ave] But the ", "tests broke."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Run it"]), brain, speaker)

    assert speaker.spoken == ["It worked.", "But the tests broke."]
    assert speaker.moods == [Mood.PLAIN, Mood.GRAVE]


def test_a_mark_in_the_middle_of_a_sentence_is_not_said():
    brain = FakeBrain([["Here is the state:\n[grave] The build broke."]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Run it"]), brain, speaker)

    assert "[grave]" not in " ".join(speaker.spoken)


def test_a_sentence_that_is_only_a_mark_is_not_said():
    brain = FakeBrain([["Done. ", "[light]"]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Run it"]), brain, speaker)

    assert speaker.spoken == ["Done."]


def test_the_apology_for_a_failed_answer_is_grave():
    brain = FakeBrain([[RuntimeError("made-up failure")]])
    speaker = FakeSpeaker()

    run_conversation(FakeListener(["Tell me"]), brain, speaker)

    assert with_apologies_named(speaker.spoken) == [APOLOGY]
    assert speaker.moods == [Mood.GRAVE]

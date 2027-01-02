import threading
import time

import pytest

from jarvia.mood import Mood
from jarvia.voice.spoken_speaker import SpokenSpeaker
from voice.voice_fakes import FakeEngine, FakeSink

# The issue allows 0.2 seconds. The test allows a little more, so a slow machine does not fail it.
STOP_LIMIT_SECONDS = 0.3


def say_in_background(speaker: SpokenSpeaker, text: str) -> threading.Thread:
    thread = threading.Thread(target=speaker.say, args=(text,), daemon=True)
    thread.start()
    return thread


def seconds_until_done(thread: threading.Thread) -> float:
    started = time.monotonic()
    thread.join(timeout=5)
    assert not thread.is_alive()
    return time.monotonic() - started


def test_plays_the_sentences_in_order():
    engine = FakeEngine()
    sink = FakeSink(engine)

    sentences = ["One.", "Three more.", "And five words follow here."]

    SpokenSpeaker(engine, sink).say(" ".join(sentences))

    assert engine.synthesized_texts == sentences
    assert sink.played_lengths() == [len(sentence) for sentence in sentences]


def test_plays_the_first_sentence_before_the_last_one_is_synthesized():
    engine = FakeEngine(hold_back="Last.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)

    thread = say_in_background(speaker, "First. Last.")
    assert sink.playing.wait(timeout=5)
    engine.release()
    seconds_until_done(thread)

    assert sink.synthesized_when_played[0] == ["First."]
    assert sink.played_lengths() == [len("First."), len("Last.")]


def test_stop_during_playback_ends_say_at_once():
    engine = FakeEngine()
    sink = FakeSink(engine, play_until_stopped=True)
    speaker = SpokenSpeaker(engine, sink)

    thread = say_in_background(speaker, "A long sentence. Never heard.")
    assert sink.playing.wait(timeout=5)
    speaker.stop()

    assert seconds_until_done(thread) < STOP_LIMIT_SECONDS
    assert sink.played_lengths() == [len("A long sentence.")]


def test_stop_just_before_a_sentence_starts_ends_say_at_once():
    engine = FakeEngine()
    sink = FakeSink(engine, play_until_stopped=True)
    speaker = SpokenSpeaker(engine, sink)
    # The stop reaches the sink before the sound starts, so the sink itself misses it.
    sink.just_before_playing = speaker.stop

    thread = say_in_background(speaker, "Cut off. Never heard.")

    assert seconds_until_done(thread) < STOP_LIMIT_SECONDS
    assert sink.played_lengths() == [len("Cut off.")]


def test_stop_during_synthesis_ends_say_at_once():
    engine = FakeEngine(hold_back="Slow to make.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)

    thread = say_in_background(speaker, "Slow to make. Never heard.")
    assert engine.held_back.wait(timeout=5)
    speaker.stop()

    assert seconds_until_done(thread) < STOP_LIMIT_SECONDS
    engine.release()
    assert sink.played_sounds == []


def test_say_after_stop_speaks_again():
    engine = FakeEngine()
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.stop()

    speaker.say("Back again.")

    assert sink.played_lengths() == [len("Back again.")]


def test_say_after_a_stop_during_synthesis_speaks_the_new_text():
    engine = FakeEngine(hold_back="Slow to make.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    thread = say_in_background(speaker, "Slow to make.")
    assert engine.held_back.wait(timeout=5)
    speaker.stop()
    seconds_until_done(thread)
    engine.release()

    speaker.say("Next.")

    assert sink.played_lengths() == [len("Next.")]


@pytest.mark.parametrize("text", ["", "   \n\n", "🎉"])
def test_an_empty_text_plays_nothing(text):
    engine = FakeEngine()
    sink = FakeSink(engine)

    SpokenSpeaker(engine, sink).say(text)

    assert engine.synthesized_texts == []
    assert sink.played_sounds == []


def test_an_engine_error_reaches_say():
    class BrokenEngine(FakeEngine):
        def synthesize(self, text, mood=Mood.PLAIN):
            raise RuntimeError("the voice broke")
            yield

    sink = FakeSink(FakeEngine())

    with pytest.raises(RuntimeError, match="the voice broke"):
        SpokenSpeaker(BrokenEngine(), sink).say("Hello.")


def test_a_sink_error_reaches_say_and_ends_the_synthesis():
    class BrokenSink(FakeSink):
        def play(self, sound, on_started=lambda: None):
            raise RuntimeError("the speaker broke")

    engine = FakeEngine(hold_back="Two.")
    speaker = SpokenSpeaker(engine, BrokenSink(engine))

    with pytest.raises(RuntimeError, match="the speaker broke"):
        speaker.say("One. Two. Three.")
    engine.release()
    time.sleep(STOP_LIMIT_SECONDS)

    assert "Three." not in engine.synthesized_texts


def test_a_long_sentence_reaches_the_engine_clause_by_clause():
    engine = FakeEngine()
    sink = FakeSink(engine)
    clauses = [
        "First we look at the whole plan,",
        "then we pick the parts we need,",
        "and after that we build the first one.",
    ]

    SpokenSpeaker(engine, sink).say(" ".join(clauses))

    assert engine.synthesized_texts == clauses
    assert sink.played_lengths() == [len(clause) for clause in clauses]


def test_a_slow_first_sound_is_logged_without_the_text(caplog):
    engine = FakeEngine()
    sink = FakeSink(engine)
    # The start of `say`, then the first sound two seconds later.
    clock_readings = iter([100.0, 102.0])
    speaker = SpokenSpeaker(engine, sink, clock=lambda: next(clock_readings))
    text = "The made-up secret plan."

    with caplog.at_level("WARNING", logger="jarvia.voice.spoken_speaker"):
        speaker.say(text)

    assert caplog.messages == [f"synthesis_slow seconds=2.0 characters={len(text)}"]
    assert "secret" not in caplog.text


class SoundReports:
    def __init__(self):
        self.reports = []

    def started(self):
        self.reports.append("started")

    def ended(self):
        self.reports.append("ended")


def test_the_start_comes_with_the_first_sound_and_not_with_the_call_of_say():
    engine = FakeEngine(hold_back="Slow to make.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    sound = SoundReports()

    thread = threading.Thread(
        target=speaker.say,
        args=("Slow to make. Then more.", Mood.PLAIN, sound.started, sound.ended),
    )
    thread.start()
    assert engine.held_back.wait(timeout=5)

    assert sound.reports == []

    engine.release()
    seconds_until_done(thread)

    assert sound.reports == ["started", "ended"]


def test_the_end_is_reported_after_stop():
    engine = FakeEngine()
    sink = FakeSink(engine, play_until_stopped=True)
    speaker = SpokenSpeaker(engine, sink)
    sound = SoundReports()

    thread = threading.Thread(
        target=speaker.say,
        args=("A long sentence. Never heard.", Mood.PLAIN, sound.started, sound.ended),
    )
    thread.start()
    assert sink.playing.wait(timeout=5)
    assert sound.reports == ["started"]
    speaker.stop()
    seconds_until_done(thread)

    assert sound.reports == ["started", "ended"]


def test_the_end_is_reported_after_an_error_of_the_sink():
    class SinkThatBreaksAfterTheFirstSound(FakeSink):
        def play(self, sound, on_started=lambda: None):
            if self.played_sounds:
                raise RuntimeError("the speaker broke")
            super().play(sound, on_started)

    engine = FakeEngine()
    speaker = SpokenSpeaker(engine, SinkThatBreaksAfterTheFirstSound(engine))
    sound = SoundReports()

    with pytest.raises(RuntimeError, match="the speaker broke"):
        speaker.say("One. Two.", on_sound_started=sound.started, on_sound_ended=sound.ended)

    assert sound.reports == ["started", "ended"]


def test_a_missing_output_reports_no_start():
    class SinkWithoutOutput(FakeSink):
        def play(self, sound, on_started=lambda: None):
            raise ValueError("no sound output has a name like 'Example Buds'")

    engine = FakeEngine()
    speaker = SpokenSpeaker(engine, SinkWithoutOutput(engine))
    sound = SoundReports()

    with pytest.raises(ValueError):
        speaker.say("Hello.", on_sound_started=sound.started, on_sound_ended=sound.ended)

    assert sound.reports == []


def test_a_quick_first_sound_logs_nothing(caplog):
    engine = FakeEngine()
    clock_readings = iter([100.0, 100.5])
    speaker = SpokenSpeaker(engine, FakeSink(engine), clock=lambda: next(clock_readings))

    with caplog.at_level("WARNING", logger="jarvia.voice.spoken_speaker"):
        speaker.say("Quick.")

    assert caplog.messages == []


def test_the_engine_gets_the_mood_for_each_clause():
    engine = FakeEngine()
    clauses = ["First we look at the whole plan,", "then we pick the parts we need."]

    SpokenSpeaker(engine, FakeSink(engine)).say(" ".join(clauses), Mood.GRAVE)

    assert engine.synthesized_texts == clauses
    assert engine.synthesized_moods == [Mood.GRAVE, Mood.GRAVE]


def test_the_silence_of_the_mood_follows_the_last_clause_and_not_the_first():
    engine = FakeEngine(silences={Mood.GRAVE: 0.3})
    sink = FakeSink(engine)
    play_times = []
    sink.just_before_playing = lambda: play_times.append(time.monotonic())
    clauses = ["First we look at the whole plan,", "then we pick the parts we need."]

    started = time.monotonic()
    SpokenSpeaker(engine, sink).say(" ".join(clauses), Mood.GRAVE)
    ended = time.monotonic()

    assert play_times[0] - started < 0.2
    assert play_times[1] - play_times[0] < 0.2
    assert ended - play_times[1] >= 0.3


def test_a_plain_sentence_has_no_silence():
    engine = FakeEngine(silences={Mood.GRAVE: 5.0})

    thread = say_in_background(SpokenSpeaker(engine, FakeSink(engine)), "Quick.")

    assert seconds_until_done(thread) < STOP_LIMIT_SECONDS


def test_stop_during_the_silence_ends_say_at_once():
    engine = FakeEngine(silences={Mood.GRAVE: 5.0})
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)

    thread = threading.Thread(target=speaker.say, args=("Bad news.", Mood.GRAVE), daemon=True)
    thread.start()
    assert sink.playing.wait(timeout=5)
    time.sleep(0.1)
    speaker.stop()

    assert seconds_until_done(thread) < STOP_LIMIT_SECONDS

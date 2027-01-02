import threading
import time

import pytest

from jarvia.mood import Mood
from jarvia.voice.spoken_speaker import SpokenSpeaker
from voice.voice_fakes import FakeEngine, FakeSink, SlowFirstEngine

# The issue allows 0.2 seconds. The test allows a little more, so a slow machine does not fail it.
STOP_LIMIT_SECONDS = 0.3


class FakeClock:
    """Gives the readings in order, and then the last one again and again."""

    def __init__(self, readings: list[float]) -> None:
        self._readings = list(readings)

    def __call__(self) -> float:
        if len(self._readings) > 1:
            return self._readings.pop(0)
        return self._readings[0]


def say_in_background(
    speaker: SpokenSpeaker, text: str, mood: Mood = Mood.PLAIN
) -> threading.Thread:
    thread = threading.Thread(target=speaker.say, args=(text, mood), daemon=True)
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
    speaker = SpokenSpeaker(engine, sink, clock=FakeClock([100.0, 102.0]))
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
    speaker = SpokenSpeaker(engine, FakeSink(engine), clock=FakeClock([100.0, 100.5]))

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


def wait_until(condition) -> bool:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_while_the_first_text_plays_the_second_one_is_already_made():
    engine = FakeEngine()
    sink = FakeSink(engine, play_until_stopped=True)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("First.", Mood.PLAIN)
    speaker.prepare("Second one.", Mood.PLAIN)

    thread = say_in_background(speaker, "First.")
    assert sink.playing.wait(timeout=5)

    assert wait_until(lambda: "Second one." in engine.synthesized_texts)
    assert sink.played_lengths() == [len("First.")]
    sink.end_the_sound()
    seconds_until_done(thread)


def test_prepared_texts_play_in_order_and_are_made_once():
    engine = FakeEngine()
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("First.", Mood.PLAIN)
    speaker.prepare("Second one.", Mood.GRAVE)
    assert wait_until(lambda: len(engine.synthesized_texts) == 2)

    speaker.say("First.", Mood.PLAIN)
    speaker.say("Second one.", Mood.GRAVE)

    assert sink.played_lengths() == [len("First."), len("Second one.")]
    assert engine.synthesized_texts == ["First.", "Second one."]
    assert engine.synthesized_moods == [Mood.PLAIN, Mood.GRAVE]


def test_say_plays_a_prepared_text_while_its_end_is_still_made():
    engine = FakeEngine(hold_back="Slow end.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("Quick start. Slow end.", Mood.PLAIN)

    thread = say_in_background(speaker, "Quick start. Slow end.")
    assert sink.playing.wait(timeout=5)
    engine.release()
    seconds_until_done(thread)

    assert sink.played_lengths() == [len("Quick start."), len("Slow end.")]


def test_after_a_stop_no_prepared_text_plays_and_the_next_text_starts_clean():
    engine = FakeEngine(hold_back="Second.")
    sink = FakeSink(engine, play_until_stopped=True)
    speaker = SpokenSpeaker(engine, sink)
    for text in ["First.", "Second.", "Third."]:
        speaker.prepare(text, Mood.PLAIN)
    thread = say_in_background(speaker, "First.")
    assert sink.playing.wait(timeout=5)
    assert engine.held_back.wait(timeout=5)

    speaker.stop()
    seconds_until_done(thread)
    engine.release()
    time.sleep(STOP_LIMIT_SECONDS)

    assert "Third." not in engine.synthesized_texts
    next_answer = say_in_background(speaker, "Next answer.")
    assert wait_until(lambda: len(sink.played_sounds) == 2)
    sink.end_the_sound()
    seconds_until_done(next_answer)
    assert sink.played_lengths() == [len("First."), len("Next answer.")]


def test_forget_prepared_drops_what_was_not_said():
    engine = FakeEngine(hold_back="Held.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("Held.", Mood.PLAIN)
    speaker.prepare("Dropped.", Mood.PLAIN)
    assert engine.held_back.wait(timeout=5)

    speaker.forget_prepared()
    engine.release()
    time.sleep(STOP_LIMIT_SECONDS)

    assert "Dropped." not in engine.synthesized_texts
    assert sink.played_sounds == []


def test_a_text_that_was_not_prepared_is_spoken_and_the_prepared_one_waits():
    engine = FakeEngine()
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("Prepared.", Mood.PLAIN)

    speaker.say("Something else.", Mood.PLAIN)
    speaker.say("Prepared.", Mood.PLAIN)

    assert sink.played_lengths() == [len("Something else."), len("Prepared.")]
    assert engine.synthesized_texts.count("Prepared.") == 1


def test_a_prepared_text_in_another_mood_is_made_again():
    engine = FakeEngine()
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("Hello.", Mood.PLAIN)

    speaker.say("Hello.", Mood.GRAVE)

    assert sink.played_lengths() == [len("Hello.")]
    assert Mood.GRAVE in engine.synthesized_moods


@pytest.mark.parametrize("prepared", [True, False])
def test_a_missing_output_makes_no_sound_in_the_engine(prepared):
    engine = FakeEngine()
    sink = FakeSink(engine)
    sink.output_is_missing = True
    speaker = SpokenSpeaker(engine, sink)
    if prepared:
        speaker.prepare("Hello.", Mood.PLAIN)

    with pytest.raises(ValueError, match="Example Buds"):
        speaker.say("Hello.", Mood.PLAIN)

    assert engine.synthesized_texts == []
    assert sink.played_sounds == []


def test_an_engine_error_of_a_prepared_text_reaches_its_say():
    class BrokenEngine(FakeEngine):
        def synthesize(self, text, mood=Mood.PLAIN):
            if text == "Broken.":
                raise RuntimeError("the voice broke")
            yield from super().synthesize(text, mood)

    engine = BrokenEngine()
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare("Fine.", Mood.PLAIN)
    speaker.prepare("Broken.", Mood.PLAIN)

    speaker.say("Fine.", Mood.PLAIN)
    with pytest.raises(RuntimeError, match="the voice broke"):
        speaker.say("Broken.", Mood.PLAIN)

    assert sink.played_lengths() == [len("Fine.")]


LONG_FIRST = "First we look at the whole plan, then we pick the parts we need."
LONG_SECOND = "After that we build the first one, and then we test it twice."


def test_the_first_text_goes_in_clauses_and_a_text_made_behind_it_in_one_piece():
    engine = FakeEngine()
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink)
    speaker.prepare(LONG_FIRST, Mood.PLAIN)
    speaker.prepare(LONG_SECOND, Mood.PLAIN)

    speaker.say(LONG_FIRST, Mood.PLAIN)
    speaker.say(LONG_SECOND, Mood.PLAIN)

    assert engine.synthesized_texts == [
        "First we look at the whole plan,",
        "then we pick the parts we need.",
        LONG_SECOND,
    ]


def test_a_later_sentence_of_one_text_goes_in_one_piece():
    engine = FakeEngine()

    SpokenSpeaker(engine, FakeSink(engine)).say(f"{LONG_FIRST} {LONG_SECOND}")

    assert engine.synthesized_texts[-1] == LONG_SECOND


def test_a_long_gap_between_two_texts_that_follow_each_other_is_logged_without_the_text(caplog):
    engine = FakeEngine()
    # For each `say`: its start, its first sound and its end.
    clock = FakeClock([100.0, 100.1, 101.0, 101.05, 101.6, 102.0])
    speaker = SpokenSpeaker(engine, FakeSink(engine), clock=clock)

    with caplog.at_level("WARNING", logger="jarvia.voice.spoken_speaker"):
        speaker.say("The made-up first part.")
        speaker.say("The made-up secret plan.")

    assert caplog.messages == ["gap_slow seconds=0.6"]
    assert "secret" not in caplog.text


def test_a_gap_while_nothing_was_there_to_say_is_not_logged(caplog):
    engine = FakeEngine()
    # The second `say` starts two seconds after the first one ended: the helper was slow.
    clock = FakeClock([100.0, 100.1, 101.0, 103.0, 103.6, 104.0])
    speaker = SpokenSpeaker(engine, FakeSink(engine), clock=clock)

    with caplog.at_level("WARNING", logger="jarvia.voice.spoken_speaker"):
        speaker.say("First.")
        speaker.say("Second.")

    assert caplog.messages == []


def test_chunks_made_at_the_same_time_play_in_their_order():
    engine = SlowFirstEngine(slow_text="First.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink, parallel_chunks=2)

    thread = say_in_background(speaker, "First. Second.")
    assert wait_until(lambda: "Second." in engine.finished_texts)
    engine.release()
    seconds_until_done(thread)

    assert engine.finished_texts == ["Second.", "First."]
    assert sink.played_lengths() == [len("First."), len("Second.")]


def test_stop_ends_the_chunks_being_made_and_none_plays_later():
    engine = SlowFirstEngine(slow_text="First.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink, parallel_chunks=2)
    speaker.prepare("First. Second.")
    speaker.prepare("Third.")

    thread = say_in_background(speaker, "First. Second.")
    assert engine.slow_started.wait(timeout=5)
    assert wait_until(lambda: "Second." in engine.finished_texts)
    speaker.stop()
    engine.release()
    seconds_until_done(thread)
    # Time for a chunk that was still being made to reach the sink, if nothing held it back.
    time.sleep(0.1)

    assert sink.played_sounds == []


def test_an_error_in_one_chunk_is_raised_by_the_say_of_its_sentence():
    engine = SlowFirstEngine(slow_text="Fine.", failing="Broken.")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink, parallel_chunks=2)
    speaker.prepare("Fine.")
    speaker.prepare("Broken.")

    assert wait_until(lambda: "Broken." in engine.finished_texts)
    engine.release()
    speaker.say("Fine.")
    with pytest.raises(RuntimeError, match="Broken"):
        speaker.say("Broken.")

    assert sink.played_lengths() == [len("Fine.")]


@pytest.mark.parametrize(("parallel_chunks", "most_at_once"), [(1, 1), (2, 2)])
def test_the_engine_gets_as_many_texts_at_once_as_the_setting_allows(parallel_chunks, most_at_once):
    engine = SlowFirstEngine(slow_text="never spoken")
    sink = FakeSink(engine)
    speaker = SpokenSpeaker(engine, sink, parallel_chunks=parallel_chunks)
    speaker.prepare("One.")
    speaker.prepare("Two.")

    speaker.say("Three. Four.")
    speaker.say("One.")
    speaker.say("Two.")

    assert engine.most_at_once == most_at_once
    assert sink.played_lengths() == [len(text) for text in ["Three.", "Four.", "One.", "Two."]]


def test_the_threads_that_make_chunks_never_hold_up_the_end_of_the_program():
    engine = SlowFirstEngine(slow_text="never spoken")
    SpokenSpeaker(engine, FakeSink(engine), parallel_chunks=3)

    chunk_threads = [thread for thread in threading.enumerate() if thread.name == "mouth-chunk"]

    assert len(chunk_threads) >= 3
    assert all(thread.daemon for thread in chunk_threads)

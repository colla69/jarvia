import numpy as np
import pytest

from jarvia.voice.audio_source import FRAME_SAMPLES, AudioSourceError
from jarvia.voice.utterance_recorder import UtteranceRecorder

from .fakes import FakeDetector, WavFileSource, numbered_sound, write_wav

SPEECH = 0.9
SILENCE = 0.1

# One frame is 0.032 seconds, and each time is rounded up to whole frames.
FRAMES_BEFORE_START = 10  # 0.3 seconds
PAUSE_FRAMES = 25  # 0.8 seconds
SHORTEST_SPEECH_FRAMES = 10  # 0.3 seconds
LONGEST_UTTERANCE_FRAMES = 1875  # 60 seconds


@pytest.fixture
def hear(tmp_path):
    """A function that gives the utterances, as lists of frame numbers, for some probabilities."""

    def utterances(probabilities, pause_seconds=0.8):
        path = tmp_path / "sound.wav"
        write_wav(path, numbered_sound(len(probabilities)))
        recorder = UtteranceRecorder(
            WavFileSource(path), FakeDetector(probabilities), pause_seconds
        )
        return [_frame_numbers(utterance) for utterance in recorder.utterances()]

    return utterances


def _frame_numbers(utterance):
    assert utterance.dtype == np.int16
    frames = utterance.reshape(-1, FRAME_SAMPLES)
    assert (frames == frames[:, :1]).all()
    return frames[:, 0].tolist()


def test_one_utterance_has_the_sound_before_its_start_and_ends_after_the_pause(hear):
    probabilities = [SILENCE] * 30 + [SPEECH] * 20 + [SILENCE] * 60

    assert hear(probabilities) == [list(range(30 - FRAMES_BEFORE_START, 50 + PAUSE_FRAMES))]


def test_speech_right_at_the_beginning_has_no_sound_before_it(hear):
    probabilities = [SPEECH] * 20 + [SILENCE] * 60

    assert hear(probabilities) == [list(range(20 + PAUSE_FRAMES))]


def test_a_pause_that_is_long_enough_makes_two_utterances(hear):
    probabilities = [SPEECH] * 20 + [SILENCE] * 50 + [SPEECH] * 20 + [SILENCE] * 50

    assert hear(probabilities) == [
        list(range(0, 20 + PAUSE_FRAMES)),
        list(range(70 - FRAMES_BEFORE_START, 90 + PAUSE_FRAMES)),
    ]


def test_a_shorter_pause_stays_inside_one_utterance(hear):
    probabilities = [SPEECH] * 20 + [SILENCE] * (PAUSE_FRAMES - 1) + [SPEECH] * 20 + [SILENCE] * 50

    assert len(hear(probabilities)) == 1


def test_the_pause_can_be_set(hear):
    probabilities = [SPEECH] * 20 + [SILENCE] * 20 + [SPEECH] * 20 + [SILENCE] * 20

    assert len(hear(probabilities, pause_seconds=0.5)) == 2


def test_speech_right_after_the_pause_still_has_the_sound_before_its_start(hear):
    probabilities = [SPEECH] * 20 + [SILENCE] * PAUSE_FRAMES + [SPEECH] * 20 + [SILENCE] * 50

    second_start = 20 + PAUSE_FRAMES
    assert hear(probabilities)[1][0] == second_start - FRAMES_BEFORE_START


def test_drops_what_is_too_short(hear):
    too_short = [SPEECH] * (SHORTEST_SPEECH_FRAMES - 1) + [SILENCE] * 50
    long_enough = [SPEECH] * SHORTEST_SPEECH_FRAMES + [SILENCE] * 50

    assert hear(too_short) == []
    assert len(hear(too_short + long_enough)) == 1


def test_cuts_an_utterance_at_60_seconds_and_loses_nothing(hear):
    probabilities = [SPEECH] * (LONGEST_UTTERANCE_FRAMES + 100) + [SILENCE] * 50

    assert hear(probabilities) == [
        list(range(LONGEST_UTTERANCE_FRAMES)),
        list(range(LONGEST_UTTERANCE_FRAMES, LONGEST_UTTERANCE_FRAMES + 100 + PAUSE_FRAMES)),
    ]


def test_silence_is_no_utterance(hear):
    assert hear([SILENCE] * 200) == []


def test_a_source_that_ends_during_speech_still_gives_the_utterance(hear):
    assert hear([SPEECH] * 20) == [list(range(20))]


def test_a_source_that_fails_raises_its_error_once():
    class FailingSource:
        def frames(self):
            yield np.zeros(FRAME_SAMPLES, dtype=np.int16)
            raise AudioSourceError("The microphone Headset is gone.")

    utterances = UtteranceRecorder(FailingSource(), FakeDetector([SPEECH]), 0.8).utterances()

    with pytest.raises(AudioSourceError, match="Headset"):
        next(utterances)
    assert list(utterances) == []


class ListOfFrames:
    def __init__(self, count):
        self._count = count

    def frames(self):
        for _ in range(self._count):
            yield np.zeros(FRAME_SAMPLES, dtype=np.int16)


def test_tells_when_an_utterance_starts_and_ends_also_for_one_that_is_dropped():
    too_short = [SPEECH] * (SHORTEST_SPEECH_FRAMES - 1) + [SILENCE] * 30
    long_enough = [SPEECH] * SHORTEST_SPEECH_FRAMES + [SILENCE] * 30
    probabilities = too_short + long_enough
    events = []
    recorder = UtteranceRecorder(
        ListOfFrames(len(probabilities)),
        FakeDetector(probabilities),
        0.8,
        on_utterance_started=lambda: events.append("started"),
        on_utterance_ended=lambda: events.append("ended"),
    )

    for _ in recorder.utterances():
        events.append("utterance")

    assert events == ["started", "ended", "started", "ended", "utterance"]


RENEW_FRAMES = 32  # 1 second
LAST_HEARING_FRAMES = 10  # 0.3 seconds of silence


def _heard_lengths(probabilities, pause_seconds=1.0):
    """The length in frames of each sound so far, and of each utterance, in their order."""
    events = []
    recorder = UtteranceRecorder(
        ListOfFrames(len(probabilities)),
        FakeDetector(probabilities),
        pause_seconds,
        renew_seconds=1.0,
        on_utterance_grew=lambda sound: events.append(("so far", len(sound) // FRAME_SAMPLES)),
    )
    for utterance in recorder.utterances():
        events.append(("utterance", len(utterance) // FRAME_SAMPLES))
    return events


def test_hands_over_the_sound_so_far_each_second_and_shortly_after_the_speech():
    probabilities = [SPEECH] * 80 + [SILENCE] * 60

    assert _heard_lengths(probabilities) == [
        ("so far", RENEW_FRAMES),
        ("so far", 2 * RENEW_FRAMES),
        ("so far", 80 + LAST_HEARING_FRAMES),
        ("utterance", 80 + 32),
    ]


def test_silence_alone_is_not_heard_again():
    probabilities = [SPEECH] * 20 + [SILENCE] * 60

    assert _heard_lengths(probabilities, pause_seconds=1.5) == [
        ("so far", 20 + LAST_HEARING_FRAMES),
        ("utterance", 20 + 47),
    ]


def test_speech_after_the_last_hearing_is_heard_before_the_utterance_ends():
    probabilities = [SPEECH] * 20 + [SILENCE] * 15 + [SPEECH] * 5 + [SILENCE] * 9

    assert _heard_lengths(probabilities) == [
        ("so far", 20 + LAST_HEARING_FRAMES),
        ("so far", 49),
        ("utterance", 49),
    ]


def test_what_is_too_short_is_never_heard():
    probabilities = [SPEECH] * (SHORTEST_SPEECH_FRAMES - 1) + [SILENCE] * 60

    assert _heard_lengths(probabilities) == []


def test_without_renewing_the_sound_so_far_is_never_handed_over():
    probabilities = [SPEECH] * 80 + [SILENCE] * 60
    heard = []
    recorder = UtteranceRecorder(
        ListOfFrames(len(probabilities)),
        FakeDetector(probabilities),
        0.8,
        on_utterance_grew=heard.append,
    )

    assert len(list(recorder.utterances())) == 1
    assert heard == []


LASTING_SPEECH_FRAMES = 16  # 0.5 seconds


class CountingFrames(ListOfFrames):
    def __init__(self, count):
        super().__init__(count)
        self.read = 0

    def frames(self):
        for frame in super().frames():
            self.read += 1
            yield frame


def _events_with_lasting_speech(probabilities):
    """The frame at which speech lasted 0.5 seconds, and the ends, in their order."""
    events = []
    source = CountingFrames(len(probabilities))
    recorder = UtteranceRecorder(
        source,
        FakeDetector(probabilities),
        0.8,
        lasting_speech_seconds=0.5,
        on_speech_lasted=lambda: events.append(("lasted", source.read)),
        on_utterance_ended=lambda: events.append(("ended", source.read)),
    )
    list(recorder.utterances())
    return events


def test_tells_once_when_speech_has_lasted_without_a_break():
    probabilities = [SILENCE] * 5 + [SPEECH] * 40 + [SILENCE] * 30

    assert _events_with_lasting_speech(probabilities) == [
        ("lasted", 5 + LASTING_SPEECH_FRAMES),
        ("ended", 45 + PAUSE_FRAMES),
    ]


def test_short_sounds_with_breaks_do_not_count_as_lasting_speech():
    short_sound = [SPEECH] * (LASTING_SPEECH_FRAMES - 1) + [SILENCE] * 3
    probabilities = short_sound * 3 + [SILENCE] * 30

    assert [name for name, _ in _events_with_lasting_speech(probabilities)] == ["ended"]


def test_each_utterance_can_tell_that_its_speech_lasted():
    one_utterance = [SPEECH] * 20 + [SILENCE] * 30

    names = [name for name, _ in _events_with_lasting_speech(one_utterance * 2)]

    assert names == ["lasted", "ended", "lasted", "ended"]

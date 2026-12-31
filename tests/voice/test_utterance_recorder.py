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

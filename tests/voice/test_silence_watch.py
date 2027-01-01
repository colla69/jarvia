import logging

import numpy as np

from jarvia.voice.silence_watch import (
    MICROPHONE_SILENT_LINE,
    MICROPHONE_SOUND_BACK_LINES,
    SilenceWatch,
)

# Small numbers keep the made-up frames short: 10 samples a second, one second per frame.
SAMPLE_RATE = 10
SILENT_SECONDS = 10.0


class FakeSource:
    """Each call of `frames` plays the same frames again."""

    def __init__(self, frames):
        self._frames = frames
        self.is_closed = False

    def frames(self):
        yield from self._frames

    def close(self):
        self.is_closed = True


def zeros(seconds):
    return [np.zeros(SAMPLE_RATE, dtype=np.int16) for _ in range(seconds)]


def sound(seconds=1):
    return [np.full(SAMPLE_RATE, 3, dtype=np.int16) for _ in range(seconds)]


def watched(frames):
    """Run the frames through a watch. Return the lines it reported and the frames it gave."""
    lines = []
    watch = SilenceWatch(FakeSource(frames), lines.append, SAMPLE_RATE, SILENT_SECONDS)
    return lines, list(watch.frames())


def test_frames_with_sound_report_nothing():
    lines, _ = watched(sound(30))

    assert lines == []


def test_ten_seconds_of_zeros_report_the_silent_line_once():
    lines, _ = watched(zeros(25))

    assert lines == [MICROPHONE_SILENT_LINE]


def test_sound_after_the_silence_reports_the_back_line_once():
    lines, _ = watched(zeros(10) + sound(3))

    silent_line, back_line = lines
    assert silent_line == MICROPHONE_SILENT_LINE
    assert back_line in MICROPHONE_SOUND_BACK_LINES


def test_the_silent_microphone_and_its_returned_sound_are_logged(caplog):
    with caplog.at_level(logging.WARNING, logger="jarvia.voice.silence_watch"):
        watched(zeros(10) + sound(3))

    assert [record.getMessage() for record in caplog.records] == [
        "microphone_silent",
        "microphone_sound_back",
    ]


def test_silence_sound_silence_reports_the_silent_line_twice():
    lines, _ = watched(zeros(10) + sound() + zeros(10))

    first_silent_line, back_line, second_silent_line = lines
    assert first_silent_line == second_silent_line == MICROPHONE_SILENT_LINE
    assert back_line in MICROPHONE_SOUND_BACK_LINES


def test_nine_seconds_of_zeros_and_then_sound_report_nothing():
    lines, _ = watched(zeros(9) + sound() + zeros(9) + sound())

    assert lines == []


def test_a_quiet_frame_with_one_sample_that_is_not_zero_is_not_silence():
    quiet = np.zeros(SAMPLE_RATE, dtype=np.int16)
    quiet[4] = -1

    lines, _ = watched([quiet] * 20)

    assert lines == []


def test_every_frame_is_passed_on_unchanged():
    frames = zeros(10) + sound(2)

    _, given = watched(frames)

    assert len(given) == len(frames)
    assert all(given_frame is frame for given_frame, frame in zip(given, frames, strict=True))


def test_close_closes_the_source():
    source = FakeSource([])

    SilenceWatch(source, print, SAMPLE_RATE).close()

    assert source.is_closed


def test_a_new_call_of_frames_starts_to_count_at_zero():
    lines = []
    watch = SilenceWatch(FakeSource(zeros(6)), lines.append, SAMPLE_RATE, SILENT_SECONDS)

    list(watch.frames())
    list(watch.frames())

    assert lines == []

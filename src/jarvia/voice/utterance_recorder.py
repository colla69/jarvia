"""Cuts the sound of a source into utterances: one for each thing the owner said."""

from collections import deque
from collections.abc import Callable, Iterator

import numpy as np

from jarvia.voice.audio_source import FRAME_SAMPLES, SAMPLE_RATE, AudioSource, Sound
from jarvia.voice.speech_detector import SpeechDetector

# The value that the makers of Silero VAD recommend.
SPEECH_THRESHOLD = 0.5
SECONDS_BEFORE_START = 0.3
SHORTEST_SPEECH_SECONDS = 0.3
LONGEST_UTTERANCE_SECONDS = 60


class UtteranceRecorder:
    """`on_utterance_started` and `on_utterance_ended` are called around each utterance, also
    around one that is dropped as too short. The end comes before the utterance is yielded.
    """

    def __init__(
        self,
        source: AudioSource,
        detector: SpeechDetector,
        pause_seconds: float,
        *,
        on_utterance_started: Callable[[], None] = lambda: None,
        on_utterance_ended: Callable[[], None] = lambda: None,
    ) -> None:
        self._source = source
        self._detector = detector
        self._pause_frames = _frame_count(pause_seconds)
        self._on_utterance_started = on_utterance_started
        self._on_utterance_ended = on_utterance_ended

    def utterances(self) -> Iterator[Sound]:
        """Yield each utterance when it has ended. An error of the source goes to the caller."""
        frames_before: deque[Sound] = deque(maxlen=_frame_count(SECONDS_BEFORE_START))
        utterance: _Utterance | None = None
        for frame in self._source.frames():
            is_speech = self._detector.speech_probability(frame) >= SPEECH_THRESHOLD
            if utterance is None:
                if not is_speech:
                    frames_before.append(frame)
                    continue
                utterance = _Utterance(frames_before)
                frames_before.clear()
                self._on_utterance_started()
            utterance.add(frame, is_speech)
            if utterance.silent_frames_at_end >= self._pause_frames or utterance.is_full():
                self._on_utterance_ended()
                if utterance.has_enough_speech():
                    yield utterance.sound()
                # The next utterance may start within this silence.
                frames_before.extend(utterance.silence_at_end())
                utterance = None
        if utterance is not None:
            self._on_utterance_ended()
            if utterance.has_enough_speech():
                yield utterance.sound()


class _Utterance:
    """The frames of one utterance while it is recorded."""

    def __init__(self, frames_before: deque[Sound]) -> None:
        self._frames = list(frames_before)
        self._speech_frames = 0
        self.silent_frames_at_end = 0

    def add(self, frame: Sound, is_speech: bool) -> None:
        self._frames.append(frame)
        if is_speech:
            self._speech_frames += 1
            self.silent_frames_at_end = 0
        else:
            self.silent_frames_at_end += 1

    def is_full(self) -> bool:
        return len(self._frames) >= _frame_count(LONGEST_UTTERANCE_SECONDS)

    def has_enough_speech(self) -> bool:
        return self._speech_frames >= _frame_count(SHORTEST_SPEECH_SECONDS)

    def silence_at_end(self) -> list[Sound]:
        return self._frames[len(self._frames) - self.silent_frames_at_end :]

    def sound(self) -> Sound:
        return np.concatenate(self._frames)


def _frame_count(seconds: float) -> int:
    """The number of whole frames that hold at least this many seconds."""
    # Whole samples first: 0.8 / 0.032 can come out a little above 25 and round up to 26.
    samples = round(seconds * SAMPLE_RATE)
    return -(-samples // FRAME_SAMPLES)

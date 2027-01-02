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
# After this much silence the owner has probably finished, so the utterance is heard once
# more. If they stay silent, that text is ready before the pause ends the utterance.
SILENCE_BEFORE_THE_LAST_HEARING_SECONDS = 0.3
NEVER = float("inf")


class UtteranceRecorder:
    """`on_utterance_started` and `on_utterance_ended` are called around each utterance, also
    around one that is dropped as too short. The end comes before the utterance is yielded.

    `on_utterance_grew` gets the sound so far while the owner still speaks: every
    `renew_seconds`, and once shortly after they fall silent. Its last call before an
    utterance is yielded always holds all the speech of that utterance. It runs in the
    thread that reads the source, and the sound that comes meanwhile waits in the source.

    `on_speech_lasted` is called each time the speech of an utterance has lasted
    `lasting_speech_seconds` without a break. A cough or a click is shorter.
    """

    def __init__(
        self,
        source: AudioSource,
        detector: SpeechDetector,
        pause_seconds: float,
        *,
        renew_seconds: float = NEVER,
        lasting_speech_seconds: float = NEVER,
        on_utterance_grew: Callable[[Sound], None] = lambda sound: None,
        on_utterance_started: Callable[[], None] = lambda: None,
        on_utterance_ended: Callable[[], None] = lambda: None,
        on_speech_lasted: Callable[[], None] = lambda: None,
    ) -> None:
        self._source = source
        self._detector = detector
        self._pause_frames = _frame_count(pause_seconds)
        self._renew_frames = NEVER if renew_seconds == NEVER else _frame_count(renew_seconds)
        self._lasting_speech_frames = (
            NEVER if lasting_speech_seconds == NEVER else _frame_count(lasting_speech_seconds)
        )
        self._on_speech_lasted = on_speech_lasted
        self._on_utterance_grew = on_utterance_grew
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
            if utterance.speech_frames_without_a_break == self._lasting_speech_frames:
                self._on_speech_lasted()
            has_ended = utterance.silent_frames_at_end >= self._pause_frames or utterance.is_full()
            if self._must_be_heard_now(utterance, has_ended):
                utterance.mark_as_heard()
                self._on_utterance_grew(utterance.sound())
            if has_ended:
                self._on_utterance_ended()
                if utterance.has_enough_speech():
                    yield utterance.sound()
                # The next utterance may start within this silence.
                frames_before.extend(utterance.silence_at_end())
                utterance = None
        if utterance is not None:
            if self._must_be_heard_now(utterance, has_ended=True):
                self._on_utterance_grew(utterance.sound())
            self._on_utterance_ended()
            if utterance.has_enough_speech():
                yield utterance.sound()

    def _must_be_heard_now(self, utterance: "_Utterance", has_ended: bool) -> bool:
        if self._renew_frames == NEVER:
            return False
        if not utterance.has_speech_not_yet_heard or not utterance.has_enough_speech():
            return False
        return (
            has_ended
            or utterance.frames_since_heard >= self._renew_frames
            or utterance.silent_frames_at_end == _LAST_HEARING_FRAMES
        )


class _Utterance:
    """The frames of one utterance while it is recorded."""

    def __init__(self, frames_before: deque[Sound]) -> None:
        self._frames = list(frames_before)
        self._speech_frames = 0
        self.silent_frames_at_end = 0
        self.speech_frames_without_a_break = 0
        self.frames_since_heard = 0
        self.has_speech_not_yet_heard = False

    def add(self, frame: Sound, is_speech: bool) -> None:
        self._frames.append(frame)
        self.frames_since_heard += 1
        if is_speech:
            self._speech_frames += 1
            self.speech_frames_without_a_break += 1
            self.silent_frames_at_end = 0
            self.has_speech_not_yet_heard = True
        else:
            self.speech_frames_without_a_break = 0
            self.silent_frames_at_end += 1

    def mark_as_heard(self) -> None:
        self.frames_since_heard = 0
        self.has_speech_not_yet_heard = False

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


_LAST_HEARING_FRAMES = _frame_count(SILENCE_BEFORE_THE_LAST_HEARING_SECONDS)

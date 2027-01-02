"""The mouth: speaks text aloud, one sentence after the other, and can be cut off."""

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from jarvia.mood import Mood
from jarvia.sentences import split_into_sentences
from jarvia.voice.audio_sink import AudioSink
from jarvia.voice.clauses import split_into_clauses
from jarvia.voice.speakable_text import speakable_text
from jarvia.voice.speech_engine import SpeechEngine, SpokenSound

# How often `say` looks whether `stop` was called while it waits for the next sound.
STOP_CHECK_SECONDS = 0.05

# A first sound that comes later than this after the start of `say` leaves a line in the log.
SLOW_SECONDS = 1.0

# Marks the end of the sounds of one text in the queue between synthesis and playback.
_NO_MORE_SOUND = None


@dataclass(frozen=True)
class _Silence:
    """A pause in the queue between synthesis and playback, after the last clause of a sentence."""

    seconds: float


logger = logging.getLogger(__name__)


def _do_nothing() -> None:
    pass


class SpokenSpeaker:
    """A `Speaker` that speaks through a speech engine and an audio sink.

    A second thread synthesizes the sentences while the first one is played, so the first
    sentence starts before the last one is ready. A long sentence goes to the engine clause by
    clause, so its first sound comes sooner. The engine speaks the text in its mood, and the
    silence of the mood follows each sentence.
    """

    def __init__(
        self,
        engine: SpeechEngine,
        sink: AudioSink,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._engine = engine
        self._sink = sink
        self._clock = clock
        # One text at a time uses the engine. A cut-off text may still finish its sentence.
        self._engine_lock = threading.Lock()
        self._current_stop_request = threading.Event()

    def say(
        self,
        text: str,
        mood: Mood = Mood.PLAIN,
        on_sound_started: Callable[[], None] = _do_nothing,
        on_sound_ended: Callable[[], None] = _do_nothing,
    ) -> None:
        """Speak the text in the mood, and return when it has ended or `stop` was called.

        `on_sound_started` is called once, when the first sound of the text plays on an open
        output. After it, `on_sound_ended` is called once when `say` ends: at the end of the
        text, after `stop`, or after an error. When no sound played, neither is called.
        """
        started = self._clock()
        stop_request = threading.Event()
        self._current_stop_request = stop_request
        sentences = list(split_into_sentences([speakable_text(text)]))
        if not sentences:
            return
        sounds: queue.Queue[SpokenSound | Exception | None] = queue.Queue()
        threading.Thread(
            target=self._synthesize_sentences,
            args=(sentences, mood, sounds, stop_request),
            daemon=True,
        ).start()
        sound_report = _SoundReport(on_sound_started)
        try:
            self._play_sounds(sounds, stop_request, started, len(text), sound_report)
        finally:
            # When the sink fails, `say` ends early. This frees the engine for the next text.
            stop_request.set()
            if sound_report.has_started:
                on_sound_ended()

    def stop(self) -> None:
        """End the text being spoken, or its silence. `say` then returns within 0.2 seconds."""
        self._current_stop_request.set()
        self._sink.stop()

    def _synthesize_sentences(
        self,
        sentences: list[str],
        mood: Mood,
        sounds: queue.Queue,
        stop_request: threading.Event,
    ) -> None:
        try:
            with self._engine_lock:
                silence_seconds = self._engine.silence_after(mood)
                for sentence in sentences:
                    for clause in split_into_clauses(sentence):
                        for sound in self._engine.synthesize(clause, mood):
                            if stop_request.is_set():
                                return
                            sounds.put(sound)
                    if silence_seconds > 0:
                        sounds.put(_Silence(silence_seconds))
        except Exception as error:
            # The error belongs to `say`, which waits on the other thread.
            sounds.put(error)
        finally:
            sounds.put(_NO_MORE_SOUND)

    def _play_sounds(
        self,
        sounds: queue.Queue,
        stop_request: threading.Event,
        started: float,
        text_length: int,
        sound_report: "_SoundReport",
    ) -> None:
        waiting_for_the_first_sound = True
        while not stop_request.is_set():
            try:
                sound = sounds.get(timeout=STOP_CHECK_SECONDS)
            except queue.Empty:
                continue
            if isinstance(sound, Exception):
                raise sound
            if sound is _NO_MORE_SOUND or stop_request.is_set():
                return
            if isinstance(sound, _Silence):
                stop_request.wait(sound.seconds)
                continue
            if waiting_for_the_first_sound:
                waiting_for_the_first_sound = False
                self._log_a_slow_first_sound(self._clock() - started, text_length)
            self._play_until_done_or_stopped(sound, stop_request, sound_report)

    def _log_a_slow_first_sound(self, seconds: float, text_length: int) -> None:
        # Only the length: the text itself never goes into the log.
        if seconds > SLOW_SECONDS:
            logger.warning("synthesis_slow seconds=%.1f characters=%d", seconds, text_length)

    def _play_until_done_or_stopped(
        self, sound: SpokenSound, stop_request: threading.Event, sound_report: "_SoundReport"
    ) -> None:
        # A stop can come in the instant before the sink starts the sound, when the sink has
        # nothing to stop yet. So the sink plays in its own thread, and after a stop this thread
        # tells the sink again and again to stop, until the sound has ended.
        playback_errors: list[Exception] = []
        player = threading.Thread(
            target=self._play_noting_errors,
            args=(sound, playback_errors, sound_report),
            daemon=True,
        )
        player.start()
        player.join(timeout=STOP_CHECK_SECONDS)
        while player.is_alive():
            if stop_request.is_set():
                self._sink.stop()
            player.join(timeout=STOP_CHECK_SECONDS)
        if playback_errors:
            raise playback_errors[0]

    def _play_noting_errors(
        self, sound: SpokenSound, playback_errors: list[Exception], sound_report: "_SoundReport"
    ) -> None:
        try:
            self._sink.play(sound, on_started=sound_report.sound_started)
        except Exception as error:
            playback_errors.append(error)


class _SoundReport:
    """Passes on the first sound of one text, once, and remembers that it did."""

    def __init__(self, on_sound_started: Callable[[], None]) -> None:
        self._on_sound_started = on_sound_started
        self.has_started = False

    def sound_started(self) -> None:
        if self.has_started:
            return
        self.has_started = True
        self._on_sound_started()

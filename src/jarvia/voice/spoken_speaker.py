"""The mouth: speaks text aloud, one sentence after the other, and can be cut off."""

import logging
import queue
import threading
import time
import weakref
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field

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

# A silence longer than this between two texts that follow each other leaves a line in the log.
GAP_SLOW_SECONDS = 0.3

# A `say` that starts this soon after the one before it ended follows it in the same answer.
# A later one waited for something else, such as the helper, and its gap is not the mouth's.
FOLLOWS_AT_ONCE_SECONDS = 0.1

# Marks the end of the sounds of one text in the queue between synthesis and playback.
_NO_MORE_SOUND = None


@dataclass(frozen=True)
class _Silence:
    """A pause in the queue between synthesis and playback, after the last clause of a sentence."""

    seconds: float


@dataclass
class _SpokenText:
    """One text on its way from the engine to the sink."""

    text: str
    mood: Mood
    sentences: list[str]
    # A text that starts from silence goes to the engine in short clauses, so it is heard sooner.
    starts_from_silence: bool
    sounds: queue.Queue[SpokenSound | _Silence | Exception | None] = field(
        default_factory=queue.Queue
    )
    stop_request: threading.Event = field(default_factory=threading.Event)


logger = logging.getLogger(__name__)


def _do_nothing() -> None:
    pass


class SpokenSpeaker:
    """A `Speaker` that speaks through a speech engine and an audio sink.

    The sound of a text is made in another thread while it is played, so the first sentence
    starts before the last one is ready. `prepare` starts that work even before `say`: one
    thread makes the sounds of the prepared texts in order, while an earlier text is heard.

    A text that starts from silence goes to the engine clause by clause, so its first sound
    comes sooner. A sentence that is made while another one plays goes in one piece. The
    engine speaks the text in its mood, and the silence of the mood follows each sentence.

    With `parallel_chunks` above 1, the engine makes up to that many clauses or sentences at
    the same time, of one text or of several prepared texts, and they still play in order.
    The engine must then allow calls from several threads at once.

    Example:
        mouth = SpokenSpeaker(engine, sink)
        mouth.prepare("First sentence.", Mood.PLAIN)
        mouth.prepare("Second sentence.", Mood.PLAIN)
        mouth.say("First sentence.", Mood.PLAIN)  # the second one is made meanwhile
        mouth.say("Second sentence.", Mood.PLAIN)
    """

    def __init__(
        self,
        engine: SpeechEngine,
        sink: AudioSink,
        clock: Callable[[], float] = time.monotonic,
        parallel_chunks: int = 1,
    ) -> None:
        self._engine = engine
        self._sink = sink
        self._clock = clock
        # With more than 1, the engine gets up to that many chunks at the same time.
        self._chunk_pool = _ChunkPool(parallel_chunks) if parallel_chunks > 1 else None
        # One text at a time uses the engine. A cut-off text may still finish its sentence.
        self._engine_lock = threading.Lock()
        self._current_stop_request = threading.Event()
        # Guards the three fields below.
        self._prepared_lock = threading.Lock()
        self._prepared: list[_SpokenText] = []
        self._is_saying = False
        self._preparing_thread: threading.Thread | None = None
        self._to_prepare: queue.Queue[_SpokenText] = queue.Queue()
        self._last_say_ended_at = -float("inf")

    def prepare(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """Start to make the sound of the text now, so that a later `say` of it starts at once.

        Returns at once. The prepared texts are made in the order of the calls.
        """
        with self._prepared_lock:
            starts_from_silence = not (self._is_saying or self._prepared)
            spoken = _spoken_text(text, mood, starts_from_silence)
            if spoken is None:
                return
            self._prepared.append(spoken)
            self._start_the_preparing_thread_once()
        self._to_prepare.put(spoken)

    def forget_prepared(self) -> None:
        """Drop the texts that are prepared and not yet said. Can be called from any thread."""
        with self._prepared_lock:
            dropped, self._prepared = self._prepared, []
        for spoken in dropped:
            spoken.stop_request.set()

    def say(
        self,
        text: str,
        mood: Mood = Mood.PLAIN,
        on_sound_started: Callable[[], None] = _do_nothing,
        on_sound_ended: Callable[[], None] = _do_nothing,
    ) -> None:
        """Speak the text in the mood, and return when it has ended or `stop` was called.

        A text that was prepared plays the sounds made for it. A prepared text before it that
        was never said is dropped.

        `on_sound_started` is called once, when the first sound of the text plays on an open
        output. After it, `on_sound_ended` is called once when `say` ends: at the end of the
        text, after `stop`, or after an error. When no sound played, neither is called.
        """
        started = self._clock()
        spoken = self._take_prepared_or_start(text, mood)
        if spoken is None:
            return
        sound_report = _SoundReport(on_sound_started)
        try:
            self._play_sounds(spoken, started, sound_report)
        finally:
            # When the sink fails, `say` ends early. This frees the engine for the next text.
            spoken.stop_request.set()
            with self._prepared_lock:
                self._is_saying = False
            self._last_say_ended_at = self._clock()
            if sound_report.has_started:
                on_sound_ended()

    def stop(self) -> None:
        """End the text being spoken, or its silence, and forget the prepared texts.

        `say` then returns within 0.2 seconds.
        """
        self._current_stop_request.set()
        self.forget_prepared()
        self._sink.stop()

    def _take_prepared_or_start(self, text: str, mood: Mood) -> _SpokenText | None:
        with self._prepared_lock:
            prepared = self._take_prepared(text, mood)
            if prepared is not None:
                self._is_saying = True
                self._current_stop_request = prepared.stop_request
                return prepared
            # Nothing was made ahead for this text, so the owner hears silence until it starts.
            spoken = _spoken_text(text, mood, starts_from_silence=True)
            if spoken is None:
                return None
            self._is_saying = True
            # Set before the engine starts, so that a `stop` during synthesis reaches this text.
            self._current_stop_request = spoken.stop_request
        # The check of the output can take a moment, so it runs on another thread too, and a
        # `stop` still reaches `say` at once.
        if self._chunk_pool is None:
            threading.Thread(target=self._synthesize, args=(spoken,), daemon=True).start()
        else:
            threading.Thread(
                target=self._start_the_chunks_in_parallel,
                args=(self._chunk_pool, spoken),
                daemon=True,
            ).start()
        return spoken

    def _take_prepared(self, text: str, mood: Mood) -> _SpokenText | None:
        """Call with `_prepared_lock` held."""
        for index, prepared in enumerate(self._prepared):
            if prepared.text == text and prepared.mood == mood:
                skipped = self._prepared[:index]
                del self._prepared[: index + 1]
                for never_said in skipped:
                    never_said.stop_request.set()
                return prepared
        return None

    def _start_the_preparing_thread_once(self) -> None:
        """Call with `_prepared_lock` held."""
        if self._preparing_thread is not None:
            return
        self._preparing_thread = threading.Thread(
            target=self._prepare_in_order, name="mouth-prepare", daemon=True
        )
        self._preparing_thread.start()

    def _prepare_in_order(self) -> None:
        while True:
            spoken = self._to_prepare.get()
            if spoken.stop_request.is_set():
                continue
            if self._chunk_pool is None:
                self._synthesize(spoken)
            else:
                self._start_the_chunks_in_parallel(self._chunk_pool, spoken)

    def _synthesize(self, spoken: _SpokenText) -> None:
        """Make the chunks of the text one after the other, and return when all are made."""
        try:
            # No sound is made for an output that is not there, such as a headset that is off.
            self._sink.check_output()
            with self._engine_lock:
                for chunk in _chunks_of(spoken, self._engine.silence_after(spoken.mood)):
                    for sound in self._engine.synthesize(chunk.text, spoken.mood):
                        if spoken.stop_request.is_set():
                            return
                        spoken.sounds.put(sound)
                    if chunk.silence_after_seconds > 0:
                        spoken.sounds.put(_Silence(chunk.silence_after_seconds))
        except Exception as error:
            # The error belongs to `say`, which waits on the other thread.
            spoken.sounds.put(error)
        finally:
            spoken.sounds.put(_NO_MORE_SOUND)

    def _start_the_chunks_in_parallel(self, pool: "_ChunkPool", spoken: _SpokenText) -> None:
        """Hand each chunk of the text to the pool, and return at once.

        The pool starts the chunks in the order they come, so the first chunk of an answer
        starts before the chunks of later sentences. Another thread puts the sounds in order.
        """
        try:
            self._sink.check_output()
            chunks = _chunks_of(spoken, self._engine.silence_after(spoken.mood))
        except Exception as error:
            spoken.sounds.put(error)
            spoken.sounds.put(_NO_MORE_SOUND)
            return
        made_chunks = [pool.submit(self._make_chunk, spoken, chunk.text) for chunk in chunks]
        threading.Thread(
            target=self._pass_on_in_order, args=(spoken, chunks, made_chunks), daemon=True
        ).start()

    def _make_chunk(self, spoken: _SpokenText, text: str) -> list[SpokenSound]:
        sounds: list[SpokenSound] = []
        if spoken.stop_request.is_set():
            return sounds
        for sound in self._engine.synthesize(text, spoken.mood):
            if spoken.stop_request.is_set():
                return []
            sounds.append(sound)
        return sounds

    def _pass_on_in_order(
        self,
        spoken: _SpokenText,
        chunks: list["_Chunk"],
        made_chunks: list[Future[list[SpokenSound]]],
    ) -> None:
        try:
            for chunk, made_chunk in zip(chunks, made_chunks, strict=True):
                sounds = made_chunk.result()
                if spoken.stop_request.is_set():
                    return
                for sound in sounds:
                    spoken.sounds.put(sound)
                if chunk.silence_after_seconds > 0:
                    spoken.sounds.put(_Silence(chunk.silence_after_seconds))
        except Exception as error:
            # The error belongs to the `say` of this text, which waits on the other thread.
            spoken.sounds.put(error)
        finally:
            # A chunk that has not started yet never starts.
            for made_chunk in made_chunks:
                made_chunk.cancel()
            spoken.sounds.put(_NO_MORE_SOUND)

    def _play_sounds(
        self, spoken: _SpokenText, started: float, sound_report: "_SoundReport"
    ) -> None:
        stop_request = spoken.stop_request
        waiting_for_the_first_sound = True
        while not stop_request.is_set():
            try:
                sound = spoken.sounds.get(timeout=STOP_CHECK_SECONDS)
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
                first_sound_at = self._clock()
                self._log_a_slow_first_sound(first_sound_at - started, len(spoken.text))
                self._log_a_slow_gap(started, first_sound_at)
            self._play_until_done_or_stopped(sound, stop_request, sound_report)

    def _log_a_slow_first_sound(self, seconds: float, text_length: int) -> None:
        # Only the length: the text itself never goes into the log.
        if seconds > SLOW_SECONDS:
            logger.warning("synthesis_slow seconds=%.1f characters=%d", seconds, text_length)

    def _log_a_slow_gap(self, started: float, first_sound_at: float) -> None:
        # The previous `say` ends after the silence of its mood, so that silence is not counted.
        previous_end = self._last_say_ended_at
        if started - previous_end > FOLLOWS_AT_ONCE_SECONDS:
            return
        gap_seconds = first_sound_at - previous_end
        if gap_seconds > GAP_SLOW_SECONDS:
            logger.warning("gap_slow seconds=%.1f", gap_seconds)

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


# Each job is its result, the function and its arguments. `None` tells a thread to end.
type _Jobs = queue.Queue[tuple[Future, Callable, tuple] | None]


class _ChunkPool:
    """A few threads that make chunks in the order they are handed in.

    Unlike `ThreadPoolExecutor`, its threads never hold up the end of the program while Piper
    still makes a chunk. They end when the pool is no longer used.
    """

    def __init__(self, thread_count: int) -> None:
        self._jobs: _Jobs = queue.Queue()
        for _ in range(thread_count):
            threading.Thread(
                target=_do_jobs, args=(self._jobs,), name="mouth-chunk", daemon=True
            ).start()
        # The threads hold only the queue, so the pool can be dropped, such as after a change
        # of the settings. Then each thread gets the sign to end.
        weakref.finalize(self, _end_the_threads, self._jobs, thread_count)

    def submit(self, job: Callable[..., list[SpokenSound]], *arguments) -> Future:
        result: Future = Future()
        self._jobs.put((result, job, arguments))
        return result


def _do_jobs(jobs: _Jobs) -> None:
    while (next_job := jobs.get()) is not None:
        result, job, arguments = next_job
        # False for a job that was cancelled before it started.
        if not result.set_running_or_notify_cancel():
            continue
        try:
            result.set_result(job(*arguments))
        except Exception as error:
            result.set_exception(error)


def _end_the_threads(jobs: _Jobs, count: int) -> None:
    for _ in range(count):
        jobs.put(None)


@dataclass(frozen=True)
class _Chunk:
    """A piece of a text that the engine gets in one call, and the silence that follows it."""

    text: str
    silence_after_seconds: float


def _chunks_of(spoken: _SpokenText, silence_seconds: float) -> list[_Chunk]:
    """The chunks of the text in order. The silence of the mood follows each sentence."""
    chunks = []
    for index, sentence in enumerate(spoken.sentences):
        must_start_soon = index == 0 and spoken.starts_from_silence
        pieces = split_into_clauses(sentence) if must_start_soon else [sentence]
        for piece in pieces[:-1]:
            chunks.append(_Chunk(piece, silence_after_seconds=0.0))
        chunks.append(_Chunk(pieces[-1], silence_after_seconds=silence_seconds))
    return chunks


def _spoken_text(text: str, mood: Mood, starts_from_silence: bool) -> _SpokenText | None:
    """The text on its way to the engine, or `None` when it holds nothing to speak."""
    sentences = list(split_into_sentences([speakable_text(text)]))
    if not sentences:
        return None
    return _SpokenText(text, mood, sentences, starts_from_silence)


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

"""The interface of a place that plays sound, and its implementation on `sounddevice`."""

import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from jarvia.voice.named_device import ChosenDevice, choose_output
from jarvia.voice.sound_library import load_sounddevice
from jarvia.voice.speech_engine import SpokenSound

# The sink writes the sound in blocks this long, and looks for a stop between two blocks.
BLOCK_SECONDS = 0.05

# How long the stream stays open after a sound, so a Bluetooth headset does not fall asleep
# between two sentences of one answer.
KEEP_OPEN_SECONDS = 20.0

# A first block that ends later than this after the start of `play` leaves a line in the log.
SLOW_SECONDS = 1.0

logger = logging.getLogger(__name__)


def _do_nothing() -> None:
    pass


class AudioSink(Protocol):
    def play(self, sound: SpokenSound, on_started: Callable[[], None] = _do_nothing) -> None:
        """Play the sound and return when it has ended or `stop` was called.

        `on_started` is called once the output is open, right before the first sound plays.
        When no output can be opened, it is not called.
        """
        ...

    def check_output(self) -> None:
        """Raise `ValueError`, as `play` would, when the output to play on is missing."""
        ...

    def stop(self) -> None:
        """End the playback at once. Safe to call from another thread."""
        ...


@dataclass
class _KeptStream:
    stream: Any
    device: ChosenDevice
    # The rate of the sounds that the stream was opened for.
    sound_rate: int
    # The rate that the stream runs at. It differs when the output refused the sound's rate.
    stream_rate: int

    def fits(self, device: ChosenDevice, sound_rate: int) -> bool:
        return (
            self.device.portaudio_device == device.portaudio_device
            and self.device.shown_name == device.shown_name
            and self.sound_rate == sound_rate
        )


class SoundDeviceSink:
    """Plays on the system's default output, or on the output that `device` names.

    The name can also be the one that the sound system on Linux shows, such as the name of a
    Bluetooth headset. Each `play` looks the output up again, so a headset that connects later
    is used from then on. While no output fits the name, `play` raises `ValueError`, and
    nothing plays on another output.

    The stream stays open for 20 seconds after a sound, and the next sound on the same output
    uses it, so a Bluetooth headset does not have to wake up for each sentence.

    Raises `PortAudioMissing` when the PortAudio library is not there.
    """

    def __init__(
        self,
        device: str = "",
        keep_open_seconds: float = KEEP_OPEN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sounddevice = load_sounddevice()
        self._wanted_device = device
        self._keep_open_seconds = keep_open_seconds
        self._clock = clock
        self._stop_request = threading.Event()
        # Guards the kept stream: neither `sounddevice` nor PortAudio guards a stream that two
        # threads use. `stop` takes no lock; it only sets the event.
        self._stream_lock = threading.Lock()
        self._kept: _KeptStream | None = None
        self._idle_timer: threading.Timer | None = None
        self._idle = False
        # Counts the calls of `play`, so a timer that fired late sees that a sound came since.
        self._plays_started = 0

    def play(self, sound: SpokenSound, on_started: Callable[[], None] = _do_nothing) -> None:
        started = self._clock()
        self._stop_request.clear()
        with self._stream_lock:
            self._cancel_idle_timer()
            self._idle = False
            self._plays_started += 1
            chosen = self._choose_output_or_close_kept_stream()
            kept = self._stream_for(chosen, sound.sample_rate)
            if kept.stream_rate != sound.sample_rate:
                sound = sound.at_rate(kept.stream_rate)
            on_started()
            self._write_in_blocks(kept.stream, sound, started)

    def check_output(self) -> None:
        # Without the lock: `play` holds it for the whole sound, and the next sentence is
        # checked while the current one plays. Only a missing output waits for the lock.
        try:
            choose_output(self._wanted_device, self._sounddevice)
        except ValueError:
            with self._stream_lock:
                self._close_kept_stream()
            raise

    def stop(self) -> None:
        self._stop_request.set()

    def close_idle_stream(self) -> None:
        """Close the kept stream if no sound is playing."""
        with self._stream_lock:
            if self._idle:
                self._close_kept_stream()

    def _close_if_no_play_since(self, plays_when_the_timer_started: int) -> None:
        """Close the kept stream if no sound was played since the timer started."""
        # `Timer.cancel` does nothing once the timer runs, and the timer may have waited for
        # the lock while a new sound played.
        with self._stream_lock:
            if self._idle and self._plays_started == plays_when_the_timer_started:
                self._close_kept_stream()

    def _choose_output_or_close_kept_stream(self) -> ChosenDevice:
        """Call with `_stream_lock` held."""
        try:
            return choose_output(self._wanted_device, self._sounddevice)
        except ValueError:
            # A headset that is gone leaves no stream behind that the sound system could
            # move to the speakers.
            self._close_kept_stream()
            raise

    def _stream_for(self, chosen: ChosenDevice, sound_rate: int) -> _KeptStream:
        if self._kept is not None and self._kept.fits(chosen, sound_rate):
            return self._kept
        self._close_kept_stream()
        # Left set on purpose: the process has one output for speech.
        os.environ.update(chosen.environment)
        try:
            stream_rate = sound_rate
            stream = self._open_stream(chosen, stream_rate)
        except self._sounddevice.PortAudioError:
            # On Linux, a device that is named reaches PortAudio without the sound system in
            # between, so nothing converts the sound for a headset that only knows 48 kHz.
            stream_rate = self._rate_of_the_device(chosen)
            stream = self._open_stream(chosen, stream_rate)
        stream.start()
        self._kept = _KeptStream(stream, chosen, sound_rate, stream_rate)
        return self._kept

    def _write_in_blocks(self, stream: Any, sound: SpokenSound, started: float) -> None:
        block_samples = max(1, int(sound.sample_rate * BLOCK_SECONDS))
        try:
            for start in range(0, len(sound.samples), block_samples):
                if self._stop_request.is_set():
                    stream.abort()
                    self._close_kept_stream()
                    return
                stream.write(sound.samples[start : start + block_samples].reshape(-1, 1))
                if start == 0:
                    self._log_a_slow_output(self._clock() - started)
        except self._sounddevice.PortAudioError:
            self._close_kept_stream()
            raise
        self._idle = True
        self._start_idle_timer()

    def _log_a_slow_output(self, seconds: float) -> None:
        if seconds > SLOW_SECONDS:
            logger.warning("output_slow seconds=%.1f", seconds)

    def _start_idle_timer(self) -> None:
        self._idle_timer = threading.Timer(
            self._keep_open_seconds, self._close_if_no_play_since, args=(self._plays_started,)
        )
        self._idle_timer.daemon = True
        self._idle_timer.start()

    def _cancel_idle_timer(self) -> None:
        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None

    def _close_kept_stream(self) -> None:
        kept, self._kept = self._kept, None
        if kept is not None:
            kept.stream.close()

    def _open_stream(self, chosen: ChosenDevice, sample_rate: int) -> Any:
        return self._sounddevice.OutputStream(
            samplerate=sample_rate, channels=1, dtype="float32", device=chosen.portaudio_device
        )

    def _rate_of_the_device(self, chosen: ChosenDevice) -> int:
        device_info = self._sounddevice.query_devices(chosen.portaudio_device, "output")
        return int(device_info["default_samplerate"])

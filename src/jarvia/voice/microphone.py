"""The microphone, through `sounddevice`, which uses the PortAudio library."""

import contextlib
import os
import queue
import threading
from collections.abc import Iterator
from types import ModuleType
from typing import Any

from jarvia.voice.audio_source import FRAME_SAMPLES, SAMPLE_RATE, AudioSourceError, Sound
from jarvia.voice.named_device import choose_input
from jarvia.voice.sound_library import PortAudioMissing, load_sounddevice

# A muted microphone still gives frames of silence. Only a lost one gives none for this long.
LONGEST_WAIT_SECONDS = 5.0
# How often a wait for a frame looks whether the microphone was closed.
_CLOSE_CHECK_SECONDS = 0.5
# The sound that waits while the listener is busy: two minutes. Later sound is lost.
_MOST_WAITING_FRAMES = 120 * SAMPLE_RATE // FRAME_SAMPLES
# 16 kHz, or else 48 kHz. On Linux, a device that is named reaches PortAudio without the sound
# system in between, so nothing converts the sound for a headset that only knows 48 kHz.
_RECORDED_SAMPLES_PER_SAMPLE = (1, 3)


class Microphone:
    """Listens to the named input device, or to the default one of the system without a name.

    The name can also be the one that the sound system on Linux shows, such as the name of a
    Bluetooth headset. Each call of `frames` looks the device up again, so a microphone that
    failed can be tried again once its device is connected.

    After `close`, the frames end at their next wait, and the stream closes. A closed
    microphone cannot be opened again.
    """

    def __init__(self, device: str = "", longest_wait_seconds: float = LONGEST_WAIT_SECONDS):
        self._wanted_device = device
        self._longest_wait_seconds = longest_wait_seconds
        self._closed = threading.Event()

    def close(self) -> None:
        """Can be called from any thread."""
        self._closed.set()

    def frames(self) -> Iterator[Sound]:
        if self._closed.is_set():
            return
        sounddevice = _load_sounddevice()
        waiting_frames: queue.Queue[Sound] = queue.Queue(maxsize=_MOST_WAITING_FRAMES)
        name = self._wanted_device or "of the system"
        try:
            chosen = choose_input(self._wanted_device, sounddevice)
            name = chosen.shown_name or sounddevice.query_devices(None, "input")["name"]
            # Left set on purpose: the process has one microphone.
            os.environ.update(chosen.environment)
            stream = self._open_stream(sounddevice, chosen.portaudio_device, waiting_frames)
        except (sounddevice.PortAudioError, ValueError) as error:
            raise _cannot_be_opened(name, error) from error
        try:
            try:
                stream.start()
            except sounddevice.PortAudioError as error:
                raise _cannot_be_opened(name, error) from error
            while (frame := self._next_frame(waiting_frames, name)) is not None:
                yield frame
        finally:
            stream.close()

    def _open_stream(
        self, sounddevice: ModuleType, device: str | None, waiting_frames: queue.Queue[Sound]
    ) -> Any:
        *first_choices, last_choice = _RECORDED_SAMPLES_PER_SAMPLE
        for recorded_samples in first_choices:
            with contextlib.suppress(sounddevice.PortAudioError):
                return self._open_stream_at(sounddevice, device, waiting_frames, recorded_samples)
        return self._open_stream_at(sounddevice, device, waiting_frames, last_choice)

    def _open_stream_at(
        self,
        sounddevice: ModuleType,
        device: str | None,
        waiting_frames: queue.Queue[Sound],
        recorded_samples: int,
    ) -> Any:
        """Open the device so that it records this many samples for each one in a frame."""

        def keep_frame(recorded, *_) -> None:
            # The mean makes new memory. The library uses the recorded memory again.
            frame = recorded[:, 0].reshape(-1, recorded_samples).mean(axis=1).astype("int16")
            with contextlib.suppress(queue.Full):
                waiting_frames.put_nowait(frame)

        return sounddevice.InputStream(
            device=device,
            samplerate=SAMPLE_RATE * recorded_samples,
            blocksize=FRAME_SAMPLES * recorded_samples,
            channels=1,
            dtype="int16",
            callback=keep_frame,
        )

    def _next_frame(self, waiting_frames: queue.Queue[Sound], name: str) -> Sound | None:
        """The next frame, or `None` once the microphone is closed."""
        waited_seconds = 0.0
        while not self._closed.is_set():
            if waited_seconds >= self._longest_wait_seconds:
                raise AudioSourceError(
                    f"The microphone {name} gives no sound any more. Is it still connected?"
                )
            wait_seconds = min(_CLOSE_CHECK_SECONDS, self._longest_wait_seconds - waited_seconds)
            try:
                return waiting_frames.get(timeout=wait_seconds)
            except queue.Empty:
                waited_seconds += wait_seconds
        return None


def _load_sounddevice() -> ModuleType:
    try:
        return load_sounddevice()
    except PortAudioMissing as error:
        raise AudioSourceError(f"The microphone cannot work. {error}") from error


def _cannot_be_opened(name: str, error: Exception) -> AudioSourceError:
    return AudioSourceError(f"The microphone {name} cannot be opened: {error}")

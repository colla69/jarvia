"""The interface of a place that plays sound, and its implementation on `sounddevice`."""

import os
import threading
from typing import Any, Protocol

from jarvia.voice.sound_library import load_sounddevice
from jarvia.voice.speech_engine import SpokenSound
from jarvia.voice.system_devices import (
    PORTAUDIO_DEVICE_OF_THE_SOUND_SYSTEM,
    environment_for_output,
    is_system_device,
)

# The sink writes the sound in blocks this long, and looks for a stop between two blocks.
BLOCK_SECONDS = 0.05


class AudioSink(Protocol):
    def play(self, sound: SpokenSound) -> None:
        """Play the sound and return when it has ended or `stop` was called."""
        ...

    def stop(self) -> None:
        """End the playback at once. Safe to call from another thread."""
        ...


class SoundDeviceSink:
    """Plays on the system's default output, or on the output that `device` names.

    Raises `PortAudioMissing` when the PortAudio library is not there.
    """

    def __init__(self, device: str = "") -> None:
        self._sounddevice = load_sounddevice()
        self._system_device = device if is_system_device(device) else ""
        if self._system_device:
            self._device = PORTAUDIO_DEVICE_OF_THE_SOUND_SYSTEM
        else:
            # An empty name means the system default, which `sounddevice` calls None.
            self._device = device or None
        self._stop_request = threading.Event()

    def play(self, sound: SpokenSound) -> None:
        # Only this thread touches the stream. `stop` from another thread only sets the event,
        # because neither `sounddevice` nor PortAudio guards a stream that two threads use.
        self._stop_request.clear()
        try:
            stream = self._open_stream(sound.sample_rate)
        except self._sounddevice.PortAudioError:
            # On Linux, a device that is named reaches PortAudio without the sound system in
            # between, so nothing converts the sound for a headset that only knows 48 kHz.
            sound = sound.at_rate(self._rate_of_the_device())
            stream = self._open_stream(sound.sample_rate)
        block_samples = max(1, int(sound.sample_rate * BLOCK_SECONDS))
        with stream:
            for start in range(0, len(sound.samples), block_samples):
                if self._stop_request.is_set():
                    stream.abort()
                    return
                stream.write(sound.samples[start : start + block_samples].reshape(-1, 1))

    def stop(self) -> None:
        self._stop_request.set()

    def _open_stream(self, sample_rate: int) -> Any:
        if self._system_device:
            # Left set on purpose: the process has one output for speech.
            os.environ.update(environment_for_output(self._system_device))
        return self._sounddevice.OutputStream(
            samplerate=sample_rate, channels=1, dtype="float32", device=self._device
        )

    def _rate_of_the_device(self) -> int:
        return int(self._sounddevice.query_devices(self._device, "output")["default_samplerate"])

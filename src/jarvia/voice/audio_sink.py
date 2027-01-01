"""The interface of a place that plays sound, and its implementation on `sounddevice`."""

import os
import threading
from typing import Any, Protocol

from jarvia.voice.named_device import choose_output
from jarvia.voice.sound_library import load_sounddevice
from jarvia.voice.speech_engine import SpokenSound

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

    The name can also be the one that the sound system on Linux shows, such as the name of a
    Bluetooth headset. Each `play` looks the output up again, so a headset that connects later
    is used from then on. While no output fits the name, `play` raises `ValueError`, and
    nothing plays on another output.

    Raises `PortAudioMissing` when the PortAudio library is not there.
    """

    def __init__(self, device: str = "") -> None:
        self._sounddevice = load_sounddevice()
        self._wanted_device = device
        # What PortAudio opens. None is the system default.
        self._device: str | None = None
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
        chosen = choose_output(self._wanted_device, self._sounddevice)
        # Left set on purpose: the process has one output for speech.
        os.environ.update(chosen.environment)
        self._device = chosen.portaudio_device
        return self._sounddevice.OutputStream(
            samplerate=sample_rate, channels=1, dtype="float32", device=self._device
        )

    def _rate_of_the_device(self) -> int:
        return int(self._sounddevice.query_devices(self._device, "output")["default_samplerate"])

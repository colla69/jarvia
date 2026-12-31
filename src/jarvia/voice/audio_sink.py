"""The interface of a place that plays sound, and its implementation on `sounddevice`."""

from typing import Protocol

from jarvia.voice.speech_engine import Sound


class AudioSink(Protocol):
    def play(self, sound: Sound) -> None:
        """Play the sound and return when it has ended or `stop` was called."""
        ...

    def stop(self) -> None:
        """End the playback at once. Safe to call from another thread."""
        ...


class SoundDeviceSink:
    """Plays on the system's default output, or on the output that `device` names."""

    def __init__(self, device: str = "") -> None:
        # The import waits until here: on Linux, `sounddevice` needs the PortAudio library, and
        # no test should need it.
        import sounddevice

        self._sounddevice = sounddevice
        # An empty name means the system default, which `sounddevice` calls None.
        self._device = device or None

    def play(self, sound: Sound) -> None:
        self._sounddevice.play(sound.samples, samplerate=sound.sample_rate, device=self._device)
        self._sounddevice.wait()

    def stop(self) -> None:
        self._sounddevice.stop()

"""The microphone, through `sounddevice`, which uses the PortAudio library."""

import contextlib
import queue
from collections.abc import Iterator
from types import ModuleType

from jarvia.voice.audio_source import FRAME_SAMPLES, SAMPLE_RATE, AudioSourceError, Sound

# A muted microphone still gives frames of silence. Only a lost one gives none for this long.
LONGEST_WAIT_SECONDS = 5.0
# The sound that waits while the listener is busy: two minutes. Later sound is lost.
_MOST_WAITING_FRAMES = 120 * SAMPLE_RATE // FRAME_SAMPLES


class Microphone:
    """Listens to the named input device, or to the default one of the system without a name."""

    def __init__(self, device: str = "", longest_wait_seconds: float = LONGEST_WAIT_SECONDS):
        self._device = device or None
        self._longest_wait_seconds = longest_wait_seconds

    def frames(self) -> Iterator[Sound]:
        sounddevice = _load_sounddevice()
        waiting_frames: queue.Queue[Sound] = queue.Queue(maxsize=_MOST_WAITING_FRAMES)

        def keep_frame(recorded, *_) -> None:
            with contextlib.suppress(queue.Full):
                # A copy, because the library uses the same memory again for the next frame.
                waiting_frames.put_nowait(recorded[:, 0].copy())

        name = self._device or "of the system"
        try:
            name = sounddevice.query_devices(self._device, "input")["name"]
            stream = sounddevice.InputStream(
                device=self._device,
                samplerate=SAMPLE_RATE,
                blocksize=FRAME_SAMPLES,
                channels=1,
                dtype="int16",
                callback=keep_frame,
            )
        except (sounddevice.PortAudioError, ValueError) as error:
            raise _cannot_be_opened(name, error) from error
        try:
            try:
                stream.start()
            except sounddevice.PortAudioError as error:
                raise _cannot_be_opened(name, error) from error
            while True:
                yield self._next_frame(waiting_frames, name)
        finally:
            stream.close()

    def _next_frame(self, waiting_frames: queue.Queue[Sound], name: str) -> Sound:
        try:
            return waiting_frames.get(timeout=self._longest_wait_seconds)
        except queue.Empty:
            raise AudioSourceError(
                f"The microphone {name} gives no sound any more. Is it still connected?"
            ) from None


def _load_sounddevice() -> ModuleType:
    # Not at the top of the file: on Linux this import fails without the PortAudio library, and
    # every part of Jarvia that needs no microphone must work there too.
    try:
        import sounddevice
    except OSError as error:
        raise AudioSourceError(
            "The microphone needs the PortAudio library. Install the package libportaudio2, "
            "or portaudio on some systems."
        ) from error
    return sounddevice


def _cannot_be_opened(name: str, error: Exception) -> AudioSourceError:
    return AudioSourceError(f"The microphone {name} cannot be opened: {error}")

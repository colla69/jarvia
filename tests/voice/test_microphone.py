import sys
from types import SimpleNamespace

import numpy as np
import pytest

from jarvia.voice.audio_source import FRAME_SAMPLES, AudioSourceError
from jarvia.voice.microphone import Microphone


class FakePortAudioError(Exception):
    pass


class FakeSoundLibrary:
    """Behaves like the parts of `sounddevice` that the microphone uses."""

    PortAudioError = FakePortAudioError

    def __init__(self, frames=(), device_error=None, start_error=None):
        self._frames = frames
        self._device_error = device_error
        self._start_error = start_error
        self.stream_options = None
        self.is_closed = False

    def query_devices(self, device, kind):
        assert kind == "input"
        if self._device_error:
            raise self._device_error
        return {"name": device or "Default headset"}

    def InputStream(self, callback, **options):  # noqa: N802
        self.stream_options = options

        def start():
            if self._start_error:
                raise self._start_error
            for frame in self._frames:
                # Like the real library, this hands out the same memory for each frame.
                shared = frame.reshape(-1, 1).copy()
                callback(shared, len(frame), None, None)
                shared[:] = -1

        def close():
            self.is_closed = True

        return SimpleNamespace(start=start, close=close)


@pytest.fixture
def install(monkeypatch):
    def install_library(**behaviour):
        library = FakeSoundLibrary(**behaviour)
        monkeypatch.setitem(sys.modules, "sounddevice", library)
        return library

    return install_library


def _frame(value):
    return np.full(FRAME_SAMPLES, value, dtype=np.int16)


def test_gives_the_frames_of_the_default_device_and_closes_it(install):
    library = install(frames=[_frame(1), _frame(2)])
    frames = Microphone().frames()

    heard = [next(frames), next(frames)]
    frames.close()

    np.testing.assert_array_equal(heard, [_frame(1), _frame(2)])
    assert library.stream_options == {
        "device": None,
        "samplerate": 16_000,
        "blocksize": FRAME_SAMPLES,
        "channels": 1,
        "dtype": "int16",
    }
    assert library.is_closed


def test_opens_the_device_from_the_settings(install):
    library = install(frames=[_frame(1)])

    next(Microphone("Headset").frames())

    assert library.stream_options["device"] == "Headset"


def test_a_microphone_that_disappears_is_one_error_with_its_name(install):
    library = install(frames=[_frame(1)])
    frames = Microphone(longest_wait_seconds=0.01).frames()
    next(frames)

    with pytest.raises(AudioSourceError, match="Default headset"):
        next(frames)
    assert list(frames) == []
    assert library.is_closed


@pytest.mark.parametrize(
    "behaviour",
    [
        {"device_error": ValueError("No input device matching")},
        {"device_error": FakePortAudioError("Error querying device -1")},
        {"start_error": FakePortAudioError("Invalid sample rate")},
    ],
)
def test_a_device_that_cannot_be_opened_is_an_error_with_its_name(install, behaviour):
    install(**behaviour)

    with pytest.raises(AudioSourceError, match="Headset"):
        next(Microphone("Headset").frames())


def test_a_missing_sound_library_is_an_error_that_names_the_package(monkeypatch):
    class FinderWithoutPortAudio:
        def find_spec(self, name, path=None, target=None):
            if name == "sounddevice":
                raise OSError("PortAudio library not found")

    monkeypatch.delitem(sys.modules, "sounddevice", raising=False)
    monkeypatch.setattr(sys, "meta_path", [FinderWithoutPortAudio(), *sys.meta_path])

    with pytest.raises(AudioSourceError, match="libportaudio2"):
        next(Microphone().frames())

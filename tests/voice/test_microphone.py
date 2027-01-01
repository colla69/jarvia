import os
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from jarvia.voice import named_device
from jarvia.voice.audio_source import FRAME_SAMPLES, AudioSourceError
from jarvia.voice.microphone import Microphone


class FakePortAudioError(Exception):
    pass


class FakeSoundLibrary:
    """Behaves like the parts of `sounddevice` that the microphone uses."""

    PortAudioError = FakePortAudioError

    def __init__(self, frames=(), device_error=None, start_error=None, refused_rates=()):
        self._frames = frames
        self._device_error = device_error
        self._start_error = start_error
        self._refused_rates = refused_rates
        self.stream_options = None
        self.is_closed = False

    def query_devices(self, device, kind):
        assert kind == "input"
        if self._device_error and device != "pulse":
            raise self._device_error
        return {"name": device or "Default headset"}

    def InputStream(self, callback, **options):  # noqa: N802
        if options["samplerate"] in self._refused_rates:
            raise self.PortAudioError("Invalid sample rate")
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


def test_close_ends_the_frames_and_closes_the_stream(install):
    library = install(frames=[_frame(1), _frame(2)])
    microphone = Microphone()
    frames = microphone.frames()
    next(frames)

    microphone.close()

    # A frame is still waiting, but a closed microphone gives no more.
    assert list(frames) == []
    assert library.is_closed


def test_a_closed_microphone_does_not_open_again(install):
    library = install(frames=[_frame(1)])
    microphone = Microphone()

    microphone.close()

    assert list(microphone.frames()) == []
    assert library.stream_options is None


def test_opens_the_device_from_the_settings(install):
    library = install(frames=[_frame(1)])

    next(Microphone("Headset").frames())

    assert library.stream_options["device"] == "Headset"


def test_a_plain_name_sets_no_source_of_the_sound_system(install, monkeypatch):
    monkeypatch.delenv("PULSE_SOURCE", raising=False)
    install(frames=[_frame(1)])

    next(Microphone("Headset").frames())

    assert "PULSE_SOURCE" not in os.environ


def test_a_system_name_opens_the_sound_system_and_names_the_source(install, monkeypatch):
    monkeypatch.setenv("PULSE_SOURCE", "made-up-other-source")
    library = install(frames=[_frame(1)])

    next(Microphone("system:alsa_input.usb-Example_Mic.mono-fallback").frames())

    assert library.stream_options["device"] == "pulse"
    assert os.environ["PULSE_SOURCE"] == "alsa_input.usb-Example_Mic.mono-fallback"


def test_a_name_that_only_the_sound_system_knows_opens_its_source(install, monkeypatch):
    monkeypatch.setenv("PULSE_SOURCE", "made-up-other-source")
    monkeypatch.setattr(
        named_device, "system_inputs_named", lambda wanted: ["bluez_input.00_00_00_00_00_01.0"]
    )
    library = install(frames=[_frame(1)], device_error=ValueError("No input device matching"))

    next(Microphone("Example Buds").frames())

    assert library.stream_options["device"] == "pulse"
    assert os.environ["PULSE_SOURCE"] == "bluez_input.00_00_00_00_00_01.0"


def test_a_microphone_that_was_away_opens_once_it_is_connected(install, monkeypatch):
    monkeypatch.setenv("PULSE_SOURCE", "made-up-other-source")
    install(frames=[_frame(1)], device_error=ValueError("No input device matching"))
    microphone = Microphone("Example Buds")

    with pytest.raises(AudioSourceError, match="no microphone has a name like 'Example Buds'"):
        next(microphone.frames())

    monkeypatch.setattr(
        named_device, "system_inputs_named", lambda wanted: ["bluez_input.00_00_00_00_00_01.0"]
    )

    np.testing.assert_array_equal(next(microphone.frames()), _frame(1))


def test_a_silent_system_device_is_an_error_with_its_system_name(install, monkeypatch):
    monkeypatch.setenv("PULSE_SOURCE", "made-up-other-source")
    install(frames=[])
    frames = Microphone("system:usb_mic", longest_wait_seconds=0.01).frames()

    with pytest.raises(AudioSourceError, match="The microphone usb_mic gives no sound"):
        next(frames)


def test_a_device_that_refuses_16_khz_is_recorded_at_48_khz_and_converted(install):
    recorded = np.tile(np.array([10, 20, 60], dtype=np.int16), FRAME_SAMPLES)
    library = install(frames=[recorded], refused_rates=(16_000,))

    frame = next(Microphone("Headset").frames())

    np.testing.assert_array_equal(frame, _frame(30))
    assert frame.dtype == np.int16
    assert library.stream_options["samplerate"] == 48_000
    assert library.stream_options["blocksize"] == 3 * FRAME_SAMPLES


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
        {"refused_rates": (16_000, 48_000)},
        {"start_error": FakePortAudioError("Device unavailable")},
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

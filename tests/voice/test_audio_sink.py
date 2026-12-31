import sys

import numpy
import pytest

from jarvia.voice.audio_sink import SoundDeviceSink
from jarvia.voice.sound_library import PortAudioMissing
from jarvia.voice.speech_engine import SpokenSound

SAMPLE_RATE = 1000
# At 1000 samples a second, a block of 0.05 seconds holds 50 samples.
BLOCK_SAMPLES = 50


class FakeStream:
    def __init__(self, library, **settings):
        self.settings = settings
        self.written_blocks = []
        self.aborted = False
        self.closed = False
        self._library = library

    def __enter__(self):
        return self

    def __exit__(self, *exception):
        self.closed = True

    def write(self, block):
        self.written_blocks.append(block)
        self._library.after_each_write()

    def abort(self):
        self.aborted = True


class FakeSoundDevice:
    """Behaves like the part of `sounddevice` that the sink uses."""

    def __init__(self):
        self.streams = []
        self.after_each_write = lambda: None

    def OutputStream(self, **settings):  # noqa: N802
        stream = FakeStream(self, **settings)
        self.streams.append(stream)
        return stream


@pytest.fixture
def library(monkeypatch):
    library = FakeSoundDevice()
    monkeypatch.setitem(sys.modules, "sounddevice", library)
    return library


def a_sound(samples: int) -> SpokenSound:
    return SpokenSound(samples=numpy.arange(samples, dtype=numpy.float32), sample_rate=SAMPLE_RATE)


def test_plays_the_whole_sound_in_short_blocks_on_the_default_output(library):
    sound = a_sound(120)

    SoundDeviceSink().play(sound)

    stream = library.streams[0]
    assert stream.settings["device"] is None
    assert stream.settings["samplerate"] == SAMPLE_RATE
    assert [len(block) for block in stream.written_blocks] == [BLOCK_SAMPLES, BLOCK_SAMPLES, 20]
    assert numpy.array_equal(numpy.concatenate(stream.written_blocks).ravel(), sound.samples)
    assert stream.closed


def test_plays_on_the_named_output(library):
    SoundDeviceSink(device="Headset").play(a_sound(10))

    assert library.streams[0].settings["device"] == "Headset"


def test_stop_ends_the_sound_after_the_current_block(library):
    sink = SoundDeviceSink()
    library.after_each_write = sink.stop

    sink.play(a_sound(500))

    stream = library.streams[0]
    assert len(stream.written_blocks) == 1
    assert stream.aborted
    assert stream.closed


def test_a_sound_after_a_stop_plays_in_full(library):
    sink = SoundDeviceSink()
    sink.stop()

    sink.play(a_sound(120))

    assert len(library.streams[0].written_blocks) == 3


def test_a_missing_sound_library_is_an_error_that_names_the_package(monkeypatch):
    class FinderWithoutPortAudio:
        def find_spec(self, name, path=None, target=None):
            if name == "sounddevice":
                raise OSError("PortAudio library not found")

    monkeypatch.delitem(sys.modules, "sounddevice", raising=False)
    monkeypatch.setattr(sys, "meta_path", [FinderWithoutPortAudio(), *sys.meta_path])

    with pytest.raises(PortAudioMissing, match="libportaudio2"):
        SoundDeviceSink()

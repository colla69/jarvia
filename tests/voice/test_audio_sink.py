import os
import sys
import threading
import time

import numpy
import pytest

from jarvia.voice import audio_sink, named_device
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
        self.started = False
        self.aborted = False
        self.closed = False
        self._library = library

    def start(self):
        self.started = True

    def write(self, block):
        assert self.started and not self.closed
        self.written_blocks.append(block)
        self._library.after_each_write()

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


class FakePortAudioError(Exception):
    pass


class FakeSoundDevice:
    """Behaves like the part of `sounddevice` that the sink uses."""

    PortAudioError = FakePortAudioError

    def __init__(self):
        self.streams = []
        self.after_each_write = lambda: None
        # The only sample rate that the output takes. None means that it takes every rate.
        self.only_rate = None
        # The outputs that PortAudio knows. None means that it knows every name.
        self.known_names = None

    def query_devices(self, device, kind):
        assert kind == "output"
        if self.known_names is not None and device not in self.known_names:
            raise ValueError(f"No output device matching {device!r}")
        return {"name": device, "default_samplerate": float(self.only_rate or 0)}

    def OutputStream(self, **settings):  # noqa: N802
        if self.only_rate not in (None, settings["samplerate"]):
            raise FakePortAudioError("Invalid sample rate")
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


def test_plays_on_the_named_output(library):
    SoundDeviceSink(device="Headset").play(a_sound(10))

    assert library.streams[0].settings["device"] == "Headset"


def test_a_plain_name_sets_no_sink_of_the_sound_system(library, monkeypatch):
    monkeypatch.delenv("PULSE_SINK", raising=False)

    SoundDeviceSink(device="Headset").play(a_sound(10))

    assert "PULSE_SINK" not in os.environ


def test_a_system_name_plays_through_the_sound_system_on_that_sink(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")

    SoundDeviceSink(device="system:alsa_output.pci-Example_Speakers").play(a_sound(10))

    assert library.streams[0].settings["device"] == "pulse"
    assert os.environ["PULSE_SINK"] == "alsa_output.pci-Example_Speakers"


def test_a_name_that_only_the_sound_system_knows_plays_on_its_sink(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")
    monkeypatch.setattr(
        named_device, "system_outputs_named", lambda wanted: ["bluez_output.00_00_00_00_00_01.1"]
    )
    library.known_names = ["pulse"]

    SoundDeviceSink(device="Example Buds").play(a_sound(10))

    assert library.streams[0].settings["device"] == "pulse"
    assert os.environ["PULSE_SINK"] == "bluez_output.00_00_00_00_00_01.1"


def test_an_output_that_is_away_plays_nowhere_and_is_found_once_it_is_back(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")
    library.known_names = ["pulse"]
    sink = SoundDeviceSink(device="Example Buds")

    with pytest.raises(ValueError, match="no sound output has a name like 'Example Buds'"):
        sink.play(a_sound(10))
    assert library.streams == []

    monkeypatch.setattr(
        named_device, "system_outputs_named", lambda wanted: ["bluez_output.00_00_00_00_00_01.1"]
    )
    sink.play(a_sound(10))

    assert library.streams[0].settings["device"] == "pulse"


def test_the_start_is_reported_on_an_open_output_before_the_first_block(library):
    blocks_when_started = []

    def note_the_start():
        stream = library.streams[0]
        assert stream.started
        blocks_when_started.append(len(stream.written_blocks))

    SoundDeviceSink().play(a_sound(120), on_started=note_the_start)

    assert blocks_when_started == [0]


def test_an_output_that_is_away_reports_no_start(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")
    library.known_names = ["pulse"]
    starts = []
    sink = SoundDeviceSink(device="Example Buds")

    with pytest.raises(ValueError):
        sink.play(a_sound(10), on_started=lambda: starts.append(1))

    assert starts == []


def test_an_output_that_refuses_the_rate_of_the_voice_gets_the_sound_at_its_own_rate(library):
    library.only_rate = 2 * SAMPLE_RATE

    SoundDeviceSink(device="Headset").play(a_sound(120))

    stream = library.streams[0]
    assert stream.settings["device"] == "Headset"
    assert stream.settings["samplerate"] == 2 * SAMPLE_RATE
    # The same 0.12 seconds, still in blocks of 0.05 seconds.
    assert [len(block) for block in stream.written_blocks] == [100, 100, 40]
    written = numpy.concatenate(stream.written_blocks).ravel()
    assert written.dtype == numpy.float32
    assert written[:4].tolist() == [0, 0.5, 1, 1.5]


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


def test_two_sounds_in_a_row_use_one_stream(library):
    sink = SoundDeviceSink(device="Headset")

    sink.play(a_sound(120))
    sink.play(a_sound(70))

    assert len(library.streams) == 1
    stream = library.streams[0]
    assert [len(block) for block in stream.written_blocks] == [50, 50, 20, 50, 20]
    assert not stream.closed


def test_a_kept_stream_at_the_rate_of_the_device_converts_each_later_sound(library):
    library.only_rate = 2 * SAMPLE_RATE
    sink = SoundDeviceSink(device="Headset")

    sink.play(a_sound(120))
    sink.play(a_sound(50))

    assert len(library.streams) == 1
    assert [len(block) for block in library.streams[0].written_blocks] == [100, 100, 40, 100]


def test_the_idle_stream_closes(library):
    sink = SoundDeviceSink()
    sink.play(a_sound(10))

    sink.close_idle_stream()

    assert library.streams[0].closed


def test_the_idle_stream_closes_by_itself_after_the_keep_open_time(library):
    sink = SoundDeviceSink(keep_open_seconds=0.01)
    sink.play(a_sound(10))

    for _ in range(100):
        if library.streams[0].closed:
            break
        time.sleep(0.02)

    assert library.streams[0].closed


def test_a_sound_after_the_close_opens_a_new_stream(library):
    sink = SoundDeviceSink()
    sink.play(a_sound(10))
    sink.close_idle_stream()

    sink.play(a_sound(10))

    assert len(library.streams) == 2
    assert library.streams[0].closed
    assert library.streams[1].written_blocks


def test_a_missing_output_closes_the_kept_stream_and_raises(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")
    library.known_names = ["pulse"]
    monkeypatch.setattr(
        named_device, "system_outputs_named", lambda wanted: ["bluez_output.00_00_00_00_00_01.1"]
    )
    sink = SoundDeviceSink(device="Example Buds")
    sink.play(a_sound(10))

    monkeypatch.setattr(named_device, "system_outputs_named", lambda wanted: [])
    with pytest.raises(ValueError, match="Is it connected"):
        sink.play(a_sound(10))

    assert len(library.streams) == 1
    assert library.streams[0].closed
    assert len(library.streams[0].written_blocks) == 1


def test_a_check_that_finds_the_output_missing_closes_the_kept_stream(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")
    library.known_names = ["pulse"]
    monkeypatch.setattr(
        named_device, "system_outputs_named", lambda wanted: ["bluez_output.00_00_00_00_00_01.1"]
    )
    sink = SoundDeviceSink(device="Example Buds")
    sink.play(a_sound(10))

    monkeypatch.setattr(named_device, "system_outputs_named", lambda wanted: [])
    with pytest.raises(ValueError, match="Is it connected"):
        sink.check_output()

    assert library.streams[0].closed


def test_a_check_does_not_wait_for_a_sound_that_plays(library):
    sink = SoundDeviceSink()
    writing = threading.Event()
    may_finish = threading.Event()

    def block_until_allowed():
        writing.set()
        may_finish.wait(timeout=5)

    library.after_each_write = block_until_allowed
    player = threading.Thread(target=sink.play, args=(a_sound(10),))
    player.start()
    try:
        assert writing.wait(timeout=5)
        checker = threading.Thread(target=sink.check_output)
        checker.start()
        checker.join(timeout=1)
        assert not checker.is_alive()
    finally:
        may_finish.set()
        player.join(timeout=5)


def test_another_output_name_opens_a_new_stream(library, monkeypatch):
    monkeypatch.setenv("PULSE_SINK", "made-up-other-sink")
    library.known_names = ["pulse"]
    monkeypatch.setattr(
        named_device, "system_outputs_named", lambda wanted: ["bluez_output.00_00_00_00_00_01.1"]
    )
    sink = SoundDeviceSink(device="Example Buds")
    sink.play(a_sound(10))

    monkeypatch.setattr(
        named_device, "system_outputs_named", lambda wanted: ["bluez_output.00_00_00_00_00_02.1"]
    )
    sink.play(a_sound(10))

    assert len(library.streams) == 2
    assert library.streams[0].closed
    assert os.environ["PULSE_SINK"] == "bluez_output.00_00_00_00_00_02.1"


def test_a_stop_closes_the_stream(library):
    sink = SoundDeviceSink()
    library.after_each_write = sink.stop
    sink.play(a_sound(500))
    library.after_each_write = lambda: None

    sink.play(a_sound(10))

    assert library.streams[0].aborted
    assert library.streams[0].closed
    assert len(library.streams) == 2


def test_a_write_error_closes_the_stream_and_raises(library):
    def broken_write():
        raise FakePortAudioError("the device went away")

    sink = SoundDeviceSink()
    library.after_each_write = broken_write

    with pytest.raises(FakePortAudioError):
        sink.play(a_sound(120))
    library.after_each_write = lambda: None
    sink.play(a_sound(10))

    assert library.streams[0].closed
    assert len(library.streams) == 2


def test_a_slow_start_of_the_output_is_logged(library, caplog):
    # The start of `play`, then the end of the first block 1.5 seconds later.
    clock_readings = iter([10.0, 11.5])
    sink = SoundDeviceSink(clock=lambda: next(clock_readings))

    with caplog.at_level("WARNING", logger="jarvia.voice.audio_sink"):
        sink.play(a_sound(120))

    assert caplog.messages == ["output_slow seconds=1.5"]


def test_a_quick_start_of_the_output_logs_nothing(library, caplog):
    clock_readings = iter([10.0, 10.2])
    sink = SoundDeviceSink(clock=lambda: next(clock_readings))

    with caplog.at_level("WARNING", logger="jarvia.voice.audio_sink"):
        sink.play(a_sound(120))

    assert caplog.messages == []


class FakeTimer:
    """Notes what the timer would call, and fires only when the test says so."""

    made = []

    def __init__(self, seconds, function, args=()):
        self.function = function
        self.args = args
        self.daemon = False
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        # Like a real timer whose function already runs: too late to cancel.
        pass

    def fire(self):
        self.function(*self.args)


def test_a_timer_that_fires_late_leaves_the_stream_of_a_newer_sound_open(library, monkeypatch):
    FakeTimer.made = []
    monkeypatch.setattr(audio_sink.threading, "Timer", FakeTimer)
    sink = SoundDeviceSink()
    sink.play(a_sound(10))
    sink.play(a_sound(10))
    first_timer, second_timer = FakeTimer.made

    first_timer.fire()
    assert not library.streams[0].closed

    second_timer.fire()
    assert library.streams[0].closed

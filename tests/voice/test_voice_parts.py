import numpy as np
import pytest

from jarvia.voice import voice_parts
from jarvia.voice.audio_source import FRAME_SAMPLES, SAMPLE_RATE
from jarvia.voice.piper_engine import VoiceMissing
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.voice_parts import VoicePartFailed, build_voice_parts


class FakeConfig:
    def section(self, section_type):
        return None


def fake_parts(monkeypatch, *, listener_error=None, mouth_error=None):
    """Replace the real parts. Return the order in which the parts were built."""
    built = []

    def build_listener(
        config,
        announce,
        on_started,
        on_ended,
        on_heard_so_far,
        on_sound_level,
        on_line,
        on_speech_lasted,
    ):
        built.append("listener")
        on_line("a line about the microphone")
        on_speech_lasted()
        if listener_error:
            raise listener_error
        return "the listener"

    def build_mouth(mouth_config, announce):
        built.append("mouth")
        if mouth_error:
            raise mouth_error
        return "the mouth"

    monkeypatch.setattr(voice_parts, "_listener", build_listener)
    monkeypatch.setattr(voice_parts, "build_mouth", build_mouth)
    return built


def test_the_mouth_is_built_before_the_listener(monkeypatch):
    built = fake_parts(monkeypatch)

    parts = build_voice_parts(FakeConfig(), print)

    assert built == ["mouth", "listener"]
    assert parts.mouth == "the mouth"
    assert parts.listener == "the listener"
    assert parts.mouth_problem is None
    assert parts.listener_problem is None


def test_a_failing_listener_leaves_the_mouth_with_the_hearing_problem(monkeypatch):
    fake_parts(monkeypatch, listener_error=TranscriberError("The speech model is broken."))

    parts = build_voice_parts(FakeConfig(), print)

    assert parts.mouth == "the mouth"
    assert parts.listener is None
    assert parts.listener_problem == "The speech model is broken."
    assert parts.mouth_problem is None


def test_a_failing_mouth_leaves_the_listener_with_the_speaking_problem(monkeypatch):
    fake_parts(monkeypatch, mouth_error=VoiceMissing("The voice is missing."))

    parts = build_voice_parts(FakeConfig(), print)

    assert parts.listener == "the listener"
    assert parts.mouth is None
    assert parts.mouth_problem == "The voice is missing."
    assert parts.listener_problem is None


def test_when_both_fail_the_error_names_both_problems(monkeypatch):
    fake_parts(
        monkeypatch,
        listener_error=TranscriberError("The speech model is broken."),
        mouth_error=VoiceMissing("The voice is missing."),
    )

    with pytest.raises(VoicePartFailed) as failure:
        build_voice_parts(FakeConfig(), print)

    assert "The speech model is broken." in str(failure.value)
    assert "The voice is missing." in str(failure.value)


def test_the_microphone_line_callback_reaches_the_listener(monkeypatch):
    fake_parts(monkeypatch)
    lines = []

    build_voice_parts(FakeConfig(), print, on_microphone_line=lines.append)

    assert lines == ["a line about the microphone"]


def test_the_lasting_speech_callback_reaches_the_listener(monkeypatch):
    fake_parts(monkeypatch)
    calls = []

    build_voice_parts(FakeConfig(), print, on_speech_lasted=lambda: calls.append("lasted"))

    assert calls == ["lasted"]


class SilentMicrophone:
    """A microphone whose earbud is out: 11 seconds of samples that are all 0."""

    def __init__(self, device):
        self.device = device

    def frames(self):
        for _ in range(11 * SAMPLE_RATE // FRAME_SAMPLES):
            yield np.zeros(FRAME_SAMPLES, dtype=np.int16)

    def close(self):
        pass


def test_the_microphone_line_callback_reaches_the_silence_watch(monkeypatch):
    monkeypatch.setattr(voice_parts, "Microphone", SilentMicrophone)
    lines = []
    notes = []

    microphone = voice_parts._microphone("Example Buds", notes.append, lines.append)
    list(microphone.frames())

    assert lines == [
        "Your microphone sends only silence. If it is a headset, check that the earbud with "
        "the microphone is in your ear and not muted."
    ]
    assert notes == []

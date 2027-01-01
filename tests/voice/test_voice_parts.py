import pytest

from jarvia.voice import voice_parts
from jarvia.voice.piper_engine import VoiceMissing
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.voice_parts import VoicePartFailed, build_voice_parts


class FakeConfig:
    def section(self, section_type):
        return None


def fake_parts(monkeypatch, *, listener_error=None, mouth_error=None):
    """Replace the real parts. Return the order in which the parts were built."""
    built = []

    def build_listener(config, announce, on_utterance_started, on_utterance_ended, on_heard_so_far):
        built.append("listener")
        if listener_error:
            raise listener_error
        return "the listener"

    def build_mouth(mouth_config, announce):
        built.append("mouth")
        if mouth_error:
            raise mouth_error
        return "the mouth"

    monkeypatch.setattr(voice_parts, "_listener", build_listener)
    monkeypatch.setattr(voice_parts, "_mouth", build_mouth)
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

import numpy as np
import onnxruntime
import pytest

from jarvia.voice import silero_detector
from jarvia.voice.audio_source import FRAME_SAMPLES
from jarvia.voice.silero_detector import SileroDetector


class FakeSession:
    """Has the inputs and outputs of the Silero model, and keeps what it was given."""

    def __init__(self):
        self.inputs = []

    def run(self, output_names, inputs):
        self.inputs.append(inputs)
        return [np.array([[0.75]], dtype=np.float32), inputs["state"] + 1]


@pytest.fixture
def session(monkeypatch, tmp_path):
    fake_session = FakeSession()
    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *_, **__: fake_session)
    monkeypatch.setattr(silero_detector, "fetch_model_file", lambda name, *_: tmp_path / name)
    return fake_session


def test_answers_how_likely_a_frame_holds_speech(session):
    probability = SileroDetector().speech_probability(np.zeros(FRAME_SAMPLES, dtype=np.int16))

    assert probability == 0.75
    assert isinstance(probability, float)


def test_gives_the_model_the_end_of_the_frame_before_and_its_own_state(session):
    detector = SileroDetector()
    detector.speech_probability(np.full(FRAME_SAMPLES, 16384, dtype=np.int16))
    detector.speech_probability(np.full(FRAME_SAMPLES, -32768, dtype=np.int16))

    first, second = session.inputs
    assert first["input"].shape == second["input"].shape == (1, 576)
    assert first["input"].dtype == np.float32
    assert first["sr"] == 16_000
    assert (first["input"][0, :64] == 0).all()
    assert (first["input"][0, 64:] == 0.5).all()
    assert (second["input"][0, :64] == 0.5).all()
    assert (second["input"][0, 64:] == -1).all()
    assert first["state"].shape == (2, 1, 128)
    assert (second["state"] == 1).all()

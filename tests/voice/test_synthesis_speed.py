import pytest

from jarvia.voice.synthesis_speed import measure_synthesis
from voice.voice_fakes import FAKE_SAMPLE_RATE, FakeEngine


@pytest.mark.parametrize("chunks_at_once", [1, 2, 3])
def test_measures_the_first_chunk_all_chunks_and_the_speech_that_came_out(chunks_at_once):
    engine = FakeEngine()
    sentences = ["One.", "Two more.", "And three."]

    times = measure_synthesis(engine, sentences, chunks_at_once)

    assert sorted(engine.synthesized_texts) == sorted(sentences)
    assert 0 <= times.first_chunk_seconds <= times.all_chunks_seconds
    assert times.speech_seconds == pytest.approx(
        sum(len(sentence) for sentence in sentences) / FAKE_SAMPLE_RATE
    )

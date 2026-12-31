import numpy
import pytest

from jarvia.settings.hearing import HearingConfig
from jarvia.voice import whisper_transcriber
from jarvia.voice.whisper_transcriber import WhisperTranscriber

ONE_SECOND = numpy.zeros(16_000, dtype=numpy.float32)


class FakeWhisper:
    """Stands in for `load_whisper`, and for the loaded model that it returns."""

    def __init__(self, text="Hello Jarvia."):
        self.text = text
        self.loads = []
        self.sounds = []

    def load(self, model_file, language, initial_prompt):
        self.loads.append((model_file, language, initial_prompt))
        return self.hear

    def hear(self, sound):
        self.sounds.append(sound)
        return self.text


@pytest.fixture
def model_file(tmp_path):
    """A model that is already on the machine, so nothing is fetched."""
    path = tmp_path / "ggml-small.bin"
    path.write_bytes(b"a made-up model")
    return path


def transcriber_with(whisper, models_folder, config=None):
    return WhisperTranscriber(
        config or HearingConfig("small", "en", ("Jarvia",)),
        models_folder,
        announce=pytest.fail,
        load_model=whisper.load,
    )


def test_the_settings_reach_the_engine(model_file):
    whisper = FakeWhisper()
    config = HearingConfig("small", "auto", ("Jarvia", "Ada"))

    transcriber_with(whisper, model_file.parent, config).transcribe(ONE_SECOND)

    assert whisper.loads == [(model_file, "auto", "Jarvia, Ada")]


def test_the_model_is_loaded_once_and_only_when_it_is_needed(model_file):
    whisper = FakeWhisper()
    transcriber = transcriber_with(whisper, model_file.parent)
    assert whisper.loads == []

    transcriber.transcribe(ONE_SECOND)
    transcriber.transcribe(ONE_SECOND)

    assert len(whisper.loads) == 1
    assert len(whisper.sounds) == 2


def test_the_text_is_cleaned_by_the_length_of_the_sound(model_file):
    transcriber = transcriber_with(FakeWhisper(" Thank you. "), model_file.parent)

    assert transcriber.transcribe(ONE_SECOND[:4_000]) == ""
    assert transcriber.transcribe(numpy.tile(ONE_SECOND, 2)) == "Thank you."


def test_whisper_gets_32_bit_sound(model_file):
    whisper = FakeWhisper()

    transcriber_with(whisper, model_file.parent).transcribe(ONE_SECOND.astype(numpy.float64))

    assert whisper.sounds[0].dtype == numpy.float32


def test_sound_in_whole_numbers_is_refused(model_file):
    transcriber = transcriber_with(FakeWhisper(), model_file.parent)

    with pytest.raises(ValueError, match="int16"):
        transcriber.transcribe(ONE_SECOND.astype(numpy.int16))


def test_the_real_engine_gets_the_settings_and_joins_its_segments(model_file, monkeypatch):
    class Segment:
        def __init__(self, text):
            self.text = text

    class FakeModel:
        def __init__(self, model, **settings):
            assert model == str(model_file)
            assert settings["language"] == "de"
            assert settings["initial_prompt"] == "Jarvia"
            # Both would write into the chat screen.
            assert settings["print_progress"] is False
            assert settings["redirect_whispercpp_logs_to"] is None

        def transcribe(self, sound):
            return [Segment("Guten Tag."), Segment("Wie geht es?")]

    monkeypatch.setattr(whisper_transcriber, "Model", FakeModel)

    hear = whisper_transcriber.load_whisper(model_file, "de", "Jarvia")

    assert hear(ONE_SECOND) == "Guten Tag. Wie geht es?"

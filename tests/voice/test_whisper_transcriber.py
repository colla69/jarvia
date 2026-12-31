import logging
import subprocess
import sys
from types import SimpleNamespace

import numpy
import pytest

from jarvia.settings.hearing import HearingConfig
from jarvia.voice import whisper_transcriber
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.whisper_transcriber import WhisperTranscriber

ONE_SECOND = numpy.zeros(16_000, dtype=numpy.int16)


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


def transcriber_with(whisper, models_folder, config=None, check_processor=lambda: None):
    return WhisperTranscriber(
        config or HearingConfig("small", "en", ("Jarvia",)),
        models_folder,
        announce=pytest.fail,
        load_model=whisper.load,
        check_processor=check_processor,
    )


def test_the_settings_reach_the_engine(model_file):
    whisper = FakeWhisper()
    config = HearingConfig("small", "auto", ("Jarvia", "Ada"))

    transcriber_with(whisper, model_file.parent, config).transcribe(ONE_SECOND)

    assert whisper.loads == [(model_file, "auto", "Jarvia, Ada")]


def test_load_loads_the_model_before_the_first_utterance_and_only_once(model_file):
    whisper = FakeWhisper()
    transcriber = transcriber_with(whisper, model_file.parent)

    transcriber.load()
    assert len(whisper.loads) == 1
    transcriber.transcribe(ONE_SECOND)

    assert len(whisper.loads) == 1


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
    assert transcriber.transcribe(numpy.tile(ONE_SECOND, 3)) == "Thank you."


def test_whisper_gets_the_sound_of_the_microphone_as_decimal_numbers(model_file):
    whisper = FakeWhisper()
    loudest_and_silent = numpy.array([-32_768, 0, 16_384], dtype=numpy.int16)

    transcriber_with(whisper, model_file.parent).transcribe(loudest_and_silent)

    assert whisper.sounds[0].dtype == numpy.float32
    assert whisper.sounds[0].tolist() == [-1.0, 0.0, 0.5]


def test_sound_in_another_format_is_refused(model_file):
    transcriber = transcriber_with(FakeWhisper(), model_file.parent)

    with pytest.raises(ValueError, match="float32"):
        transcriber.transcribe(ONE_SECOND.astype(numpy.float32))


def test_a_processor_that_whisper_would_crash_on_stops_before_the_fetch(tmp_path):
    def refuse():
        raise TranscriberError("made-up processor problem")

    whisper = FakeWhisper()
    # The folder holds no model, and `announce` fails the test if a fetch starts.
    transcriber = transcriber_with(whisper, tmp_path, check_processor=refuse)

    with pytest.raises(TranscriberError, match="made-up processor problem"):
        transcriber.transcribe(ONE_SECOND)

    assert whisper.loads == []


def test_the_engine_is_not_imported_before_the_check():
    """The import already runs machine code, which may not fit the processor."""
    program = (
        "import sys, jarvia.voice.whisper_transcriber\n"
        "sys.exit('_pywhispercpp' in sys.modules or 'pywhispercpp' in sys.modules)"
    )

    assert subprocess.run([sys.executable, "-c", program]).returncode == 0


def test_the_time_of_each_transcription_is_logged_without_the_words(model_file, caplog):
    transcriber = transcriber_with(FakeWhisper("a private sentence"), model_file.parent)

    with caplog.at_level(logging.INFO):
        transcriber.transcribe(ONE_SECOND)
        transcriber.transcribe(ONE_SECOND)

    lines = [record.getMessage() for record in caplog.records]
    assert len(lines) == 2
    assert all(line.startswith("speech_transcribed") for line in lines)
    assert "1.0 seconds of sound" in lines[0]
    assert "small" in lines[0]
    assert "a private sentence" not in caplog.text


class FakeEngine:
    """Stands in for the `pywhispercpp` package, which reports its problems only as log lines."""

    def __init__(self):
        self.settings = None
        self.texts = []
        self.log_lines = []
        self.load_error = None
        self._log = None

    def whisper_log_set(self, log):
        self._log = log

    def Model(self, model, **settings):
        if self.load_error:
            raise self.load_error
        self.settings = {"model": model, **settings}
        # whisper.cpp does not know "auto" as a name, but then detects the language.
        self._log(4, "whisper_lang_id: unknown language 'auto'\n")
        return self

    def transcribe(self, sound):
        for level, line in self.log_lines:
            self._log(level, line)
        return [SimpleNamespace(text=text) for text in self.texts]


@pytest.fixture
def engine(monkeypatch):
    fake_engine = FakeEngine()
    monkeypatch.setitem(sys.modules, "_pywhispercpp", fake_engine)
    monkeypatch.setitem(sys.modules, "pywhispercpp", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "pywhispercpp.model", fake_engine)
    monkeypatch.setattr(whisper_transcriber, "load_engine_libraries", lambda folder, load: [])
    return fake_engine


def test_the_engine_libraries_are_loaded_before_the_engine_is_imported(
    engine, model_file, monkeypatch
):
    # Until the libraries are loaded, the engine cannot be imported, as with a built package.
    monkeypatch.setitem(sys.modules, "_pywhispercpp", None)

    def load_libraries(folder, load):
        sys.modules["_pywhispercpp"] = engine
        return []

    monkeypatch.setattr(whisper_transcriber, "load_engine_libraries", load_libraries)

    hear = whisper_transcriber.load_whisper(model_file, "en", "")

    assert hear(ONE_SECOND) == ""


def test_the_engine_gets_the_settings_and_its_segments_are_joined(engine, model_file):
    engine.texts = ["Guten Tag.", "Wie geht es?"]

    hear = whisper_transcriber.load_whisper(model_file, "de", "Jarvia")

    assert hear(ONE_SECOND) == "Guten Tag. Wie geht es?"
    assert engine.settings == {
        "model": str(model_file),
        "language": "de",
        "initial_prompt": "Jarvia",
        # Both would write into the chat screen.
        "print_progress": False,
        "redirect_whispercpp_logs_to": None,
    }


def test_a_failed_transcription_is_not_taken_for_silence(engine, model_file):
    engine.log_lines = [(4, "whisper_full_with_state: failed to encode\n")]
    hear = whisper_transcriber.load_whisper(model_file, "auto", "")

    with pytest.raises(TranscriberError, match="failed to encode"):
        hear(ONE_SECOND)

    engine.log_lines = []
    assert hear(ONE_SECOND) == ""


def test_the_other_log_lines_of_the_engine_are_no_failure(engine, model_file):
    engine.log_lines = [(2, "auto-detected language: it\n"), (3, "a made-up warning\n")]
    hear = whisper_transcriber.load_whisper(model_file, "auto", "")

    assert hear(ONE_SECOND) == ""


def test_a_model_file_that_cannot_be_loaded_is_named(engine, model_file):
    engine.load_error = RuntimeError("whisper.cpp failed to load the model")

    with pytest.raises(TranscriberError, match="ggml-small.bin cannot be loaded.*Delete"):
        whisper_transcriber.load_whisper(model_file, "en", "")

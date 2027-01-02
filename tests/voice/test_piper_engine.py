import hashlib
import shlex
import sys
import threading
import time
from types import SimpleNamespace

import numpy
import pytest

from jarvia.mood import Mood
from jarvia.voice import piper_engine
from jarvia.voice.model_files import ModelFileError
from jarvia.voice.piper_engine import (
    DEFAULT_VOICE,
    PLAIN_VOICE_FOR_EVERY_MOOD,
    PiperEngine,
    VoiceMissing,
    ensure_voice,
    voice_model_path,
)

MADE_UP_FILES = {
    "en_GB-alan-medium.onnx": b"a made-up voice",
    "en_GB-alan-medium.onnx.json": b'{"audio": {"sample_rate": 22050}}',
}


@pytest.fixture(autouse=True)
def helper(tmp_path, monkeypatch):
    folder = tmp_path / "my helper"
    folder.mkdir()
    monkeypatch.setenv("JARVIA_HOME", str(folder))
    return folder


@pytest.fixture
def web_folder(tmp_path, monkeypatch):
    """The voice files on this machine instead of Hugging Face, with their real checksums."""
    folder = tmp_path / "web"
    folder.mkdir()
    for name, content in MADE_UP_FILES.items():
        (folder / name).write_bytes(content)
    checksums = {
        name: hashlib.sha256(content).hexdigest() for name, content in MADE_UP_FILES.items()
    }
    monkeypatch.setattr(piper_engine, "DEFAULT_VOICE_ADDRESS", folder.as_uri())
    monkeypatch.setattr(piper_engine, "DEFAULT_VOICE_CHECKSUMS", checksums)
    return folder


def test_the_default_voice_is_announced_and_fetched_once(helper, web_folder):
    lines = []

    path = ensure_voice(DEFAULT_VOICE, lines.append)
    again = ensure_voice(DEFAULT_VOICE, lines.append)

    models = helper / "models"
    assert path == again == models / "en_GB-alan-medium.onnx"
    for name, content in MADE_UP_FILES.items():
        assert (models / name).read_bytes() == content
    assert lines == [
        f"Fetching the voice en_GB-alan-medium, about 63 MB, from Hugging Face into {models}."
    ]


def test_the_fetched_voice_stays_out_of_git(helper, web_folder):
    ensure_voice(DEFAULT_VOICE, print)

    assert (helper / "models" / ".gitignore").read_text(encoding="utf-8") == "*\n"


def test_a_missing_settings_file_of_the_default_voice_is_fetched_alone(helper, web_folder):
    models = helper / "models"
    models.mkdir()
    (models / "en_GB-alan-medium.onnx").write_bytes(b"the voice that is there")

    ensure_voice(DEFAULT_VOICE, print)

    assert (models / "en_GB-alan-medium.onnx").read_bytes() == b"the voice that is there"
    assert (models / "en_GB-alan-medium.onnx.json").exists()


def test_a_default_voice_with_the_wrong_checksum_is_refused(helper, web_folder):
    (web_folder / "en_GB-alan-medium.onnx").write_bytes(b"an error page")

    with pytest.raises(ModelFileError, match="wrong checksum"):
        ensure_voice(DEFAULT_VOICE, print)

    assert not (helper / "models" / "en_GB-alan-medium.onnx").exists()


def test_another_voice_is_not_fetched(helper, web_folder):
    lines = []

    path = ensure_voice("de_DE-thorsten-medium", lines.append)

    assert path == helper / "models" / "de_DE-thorsten-medium.onnx"
    assert lines == []
    assert not path.exists()


def test_the_voice_lies_in_the_models_folder_of_the_helper_folder(helper):
    path = voice_model_path("en_GB-alan-medium")

    assert path == helper / "models" / "en_GB-alan-medium.onnx"


def test_a_missing_voice_names_a_command_for_the_python_of_jarvia(helper):
    path = voice_model_path("en_GB-alan-medium")

    with pytest.raises(VoiceMissing) as error_info:
        PiperEngine(path)

    command = str(error_info.value).split("Fetch it with: ", 1)[1]
    assert shlex.split(command) == [
        sys.executable,
        "-m",
        "piper_tts.download_voices",
        "en_GB-alan-medium",
        "--download-dir",
        str(helper / "models"),
    ]


def test_a_missing_voice_keeps_the_models_folder_out_of_git(helper):
    with pytest.raises(VoiceMissing):
        PiperEngine(voice_model_path("en_GB-alan-medium"))

    assert (helper / "models" / ".gitignore").read_text(encoding="utf-8") == "*\n"


def test_a_missing_voice_in_another_folder_leaves_its_gitignore_alone(tmp_path):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("build/\n", encoding="utf-8")

    with pytest.raises(VoiceMissing):
        PiperEngine(tmp_path / "my-voice.onnx")

    assert gitignore.read_text(encoding="utf-8") == "build/\n"


def test_a_voice_without_its_settings_file_is_missing(helper):
    path = voice_model_path("en_GB-alan-medium")
    path.parent.mkdir()
    path.write_bytes(b"a made-up voice")

    with pytest.raises(VoiceMissing, match="en_GB-alan-medium"):
        PiperEngine(path)


class FakeSynthesisConfig:
    def __init__(self, **values):
        self.values = values


class FakePiperVoice:
    """Stands in for a loaded Piper voice, and keeps the settings of each synthesis."""

    config = SimpleNamespace(noise_scale=0.667, noise_w_scale=0.8)

    def __init__(self):
        self.used_configs = []

    @classmethod
    def load(cls, model_path):
        return cls()

    session = "the session of Piper's own load"

    def phonemize(self, text):
        return [[text]]

    def synthesize(self, text, syn_config):
        self.phonemize(text)
        self.used_configs.append(syn_config.values)
        yield SimpleNamespace(
            audio_float_array=numpy.zeros(len(text), dtype=numpy.float32), sample_rate=22050
        )


@pytest.fixture
def fake_piper(monkeypatch, helper):
    piper_module = SimpleNamespace(PiperVoice=FakePiperVoice, SynthesisConfig=FakeSynthesisConfig)
    monkeypatch.setitem(sys.modules, "piper_tts", piper_module)
    models = helper / "models"
    models.mkdir()
    for name, content in MADE_UP_FILES.items():
        (models / name).write_bytes(content)
    return voice_model_path(DEFAULT_VOICE)


def synthesis_values(engine, mood):
    list(engine.synthesize("A made-up sentence.", mood))
    return engine._voice.used_configs[-1]


def test_a_plain_sentence_gets_the_values_of_a_voice_without_moods(fake_piper):
    engine = PiperEngine(fake_piper, speed=1.25)

    assert synthesis_values(engine, Mood.PLAIN) == {
        "length_scale": 0.8,
        "noise_scale": 0.667,
        "noise_w_scale": 0.8,
        "volume": 1.0,
    }
    assert engine.silence_after(Mood.PLAIN) == 0


def test_a_grave_sentence_is_slower_quieter_and_followed_by_silence(fake_piper):
    engine = PiperEngine(fake_piper, speed=1.25)

    grave = synthesis_values(engine, Mood.GRAVE)
    plain = synthesis_values(engine, Mood.PLAIN)

    assert grave["length_scale"] > plain["length_scale"]
    assert grave["volume"] < plain["volume"]
    assert engine.silence_after(Mood.GRAVE) > 0


def test_each_mood_sounds_different(fake_piper):
    engine = PiperEngine(fake_piper)

    values = [synthesis_values(engine, mood) for mood in Mood]

    assert len({tuple(sorted(value.items())) for value in values}) == len(Mood)


def test_without_moods_every_mood_sounds_plain(fake_piper):
    engine = PiperEngine(fake_piper, mood_voices=PLAIN_VOICE_FOR_EVERY_MOOD)

    plain = synthesis_values(engine, Mood.PLAIN)

    for mood in Mood:
        assert synthesis_values(engine, mood) == plain
        assert engine.silence_after(mood) == 0


class FakeSessionOptions:
    intra_op_num_threads = 0


class FakeInferenceSession:
    def __init__(self, path, sess_options, providers):
        self.path = path
        self.options = sess_options


@pytest.fixture
def fake_onnxruntime(monkeypatch):
    module = SimpleNamespace(
        SessionOptions=FakeSessionOptions, InferenceSession=FakeInferenceSession
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", module)


def test_without_threads_the_voice_keeps_pipers_own_session(fake_piper, fake_onnxruntime):
    engine = PiperEngine(fake_piper)

    assert engine._voice.session == "the session of Piper's own load"


def test_with_threads_the_voice_runs_on_that_many_threads(fake_piper, fake_onnxruntime):
    engine = PiperEngine(fake_piper, threads=3)

    assert engine._voice.session.options.intra_op_num_threads == 3
    assert engine._voice.session.path == str(fake_piper)


def test_with_threads_only_one_text_at_a_time_is_phonemized(
    fake_piper, fake_onnxruntime, monkeypatch
):
    inside = threading.Event()
    leave = threading.Event()
    another_was_inside = []

    def slow_phonemize(voice, text):
        another_was_inside.append(inside.is_set())
        inside.set()
        leave.wait(timeout=5)
        inside.clear()
        return [[text]]

    monkeypatch.setattr(FakePiperVoice, "phonemize", slow_phonemize)
    engine = PiperEngine(fake_piper, threads=2)
    threads = [
        threading.Thread(target=lambda: list(engine.synthesize("A made-up sentence.")))
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    assert inside.wait(timeout=5)
    # Time for the second thread to come in, if nothing held it back.
    time.sleep(0.1)
    leave.set()
    for thread in threads:
        thread.join(timeout=5)

    assert another_was_inside == [False, False]


@pytest.mark.parametrize(
    ("parallel_chunks", "cores", "threads"),
    [(1, 8, None), (2, 8, 4), (3, 8, 2), (4, 2, 1)],
)
def test_the_cores_are_divided_between_the_chunks(parallel_chunks, cores, threads):
    assert piper_engine.threads_for_each_chunk(parallel_chunks, cores) == threads

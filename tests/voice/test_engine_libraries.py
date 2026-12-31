import pytest

from jarvia.voice import engine_libraries
from jarvia.voice.engine_libraries import ENGINE_LIBRARY_NAMES, load_engine_libraries
from jarvia.voice.transcriber import TranscriberError


class RecordingLoad:
    def __init__(self, error=None):
        self.paths = []
        self.error = error

    def __call__(self, path):
        self.paths.append(path)
        if self.error:
            raise self.error


@pytest.fixture(autouse=True)
def on_linux(monkeypatch):
    monkeypatch.setattr(engine_libraries.sys, "platform", "linux")


def make_libraries(folder, names):
    for name in names:
        (folder / name).write_bytes(b"made-up library")


def test_all_libraries_are_loaded_in_order(tmp_path):
    make_libraries(tmp_path, reversed(ENGINE_LIBRARY_NAMES))
    load = RecordingLoad()

    loaded = load_engine_libraries(tmp_path, load)

    expected = [str(tmp_path / name) for name in ENGINE_LIBRARY_NAMES]
    assert load.paths == expected
    assert [str(path) for path in loaded] == expected


def test_a_build_without_the_graphics_card_skips_its_library(tmp_path):
    without_vulkan = [name for name in ENGINE_LIBRARY_NAMES if name != "libggml-vulkan.so.0"]
    make_libraries(tmp_path, without_vulkan)
    load = RecordingLoad()

    load_engine_libraries(tmp_path, load)

    assert load.paths == [str(tmp_path / name) for name in without_vulkan]


def test_the_ready_made_package_loads_nothing(tmp_path):
    load = RecordingLoad()

    assert load_engine_libraries(tmp_path, load) == []
    assert load.paths == []


def test_a_library_that_cannot_be_loaded_is_named(tmp_path):
    make_libraries(tmp_path, ["libwhisper.so.1"])
    load = RecordingLoad(error=OSError("made-up symbol missing"))

    with pytest.raises(TranscriberError, match="libwhisper.so.1"):
        load_engine_libraries(tmp_path, load)


def test_nothing_is_loaded_outside_linux(tmp_path, monkeypatch):
    monkeypatch.setattr(engine_libraries.sys, "platform", "darwin")
    make_libraries(tmp_path, ENGINE_LIBRARY_NAMES)
    load = RecordingLoad()

    assert load_engine_libraries(tmp_path, load) == []
    assert load.paths == []

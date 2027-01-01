import io
import json

import pytest

from fakes import FakeBrain
from jarvia.cli import main


@pytest.fixture
def book_path(config_path, tmp_path):
    """The only book of the library in the settings."""
    folder = tmp_path / "books"
    folder.mkdir()
    path = folder / "Made-Up Voyage.txt"
    path.write_text("Chapter 1\n\nWe left the harbour. The sea was calm.\n")
    config_path.write_text(f'{config_path.read_text()}[library]\nfolder = "{folder}"\n')
    return path


def test_chat_reads_a_book_and_the_brain_gets_only_the_rest(
    book_path, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        "sys.stdin", io.StringIO("read voyage\nwhere are we\nHow is the build?\nstop\n")
    )
    brain = FakeBrain([["Done."]])

    assert main(["chat"], lambda config, _: brain) == 0

    lines = capsys.readouterr().out.splitlines()
    assert "Made-Up Voyage, Chapter 1, 0 percent." in lines
    assert "Done." in lines
    assert "Stopped." in lines
    assert brain.questions == ["How is the build?"]
    bookmarks = json.loads((tmp_path / "bookmarks.json").read_text())
    assert bookmarks["last_book"] == str(book_path)


def test_run_reads_a_book_too(book_path, desk):
    desk.utterances = ["read voyage", "stop"]

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert "Stopped." in desk.windows[0].spoken


def test_a_missing_library_folder_does_not_stop_the_conversation(
    config_path, tmp_path, monkeypatch, capsys, caplog
):
    config_path.write_text(f'[brain]\n[library]\nfolder = "{tmp_path / "missing"}"\n')
    monkeypatch.setattr("sys.stdin", io.StringIO("read voyage\nHi\n"))

    assert main(["chat"], lambda config, _: FakeBrain([["Hello."]])) == 0

    assert capsys.readouterr().out == "No book matches that.\nHello.\n"
    assert "library_folder_missing" in caplog.text


def test_without_a_library_every_utterance_reaches_the_brain(config_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("read voyage\n"))
    brain = FakeBrain([["Hello."]])

    assert main(["chat"], lambda config, _: brain) == 0

    assert brain.questions == ["read voyage"]

import pytest

from jarvia.cli import main
from jarvia.session_board import CardState, cards, set_card


@pytest.fixture
def board_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    return tmp_path / "board"


def test_board_set_records_the_state_and_the_text(board_folder, capsys):
    assert main(["board", "set", "alpha one", "asks", "Shall", "I", "push?"]) == 0

    assert capsys.readouterr().out == ""
    [card] = cards(board_folder)
    assert card.session_name == "alpha one"
    assert card.state is CardState.ASKS
    assert card.text == "Shall I push?"


def test_board_set_with_an_unknown_state_fails_with_one_line(board_folder, capsys):
    assert main(["board", "set", "alpha", "sleeping"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1
    assert cards(board_folder) == []


def test_board_seen_keeps_exactly_the_named_sessions(board_folder, capsys):
    set_card(board_folder, "gone", CardState.WORKING)

    assert main(["board", "seen", "alpha", "beta two"]) == 0

    assert capsys.readouterr().out == ""
    assert sorted(card.session_name for card in cards(board_folder)) == ["alpha", "beta two"]


def test_board_seen_without_a_name_empties_the_board(board_folder):
    set_card(board_folder, "alpha", CardState.WORKING)

    assert main(["board", "seen"]) == 0

    assert cards(board_folder) == []


def test_board_remove_takes_the_session_off(board_folder, capsys):
    set_card(board_folder, "alpha", CardState.WORKING)

    assert main(["board", "remove", "alpha"]) == 0

    assert capsys.readouterr().out == ""
    assert cards(board_folder) == []


def test_board_list_prints_one_line_for_each_card(board_folder, capsys):
    set_card(board_folder, "beta", CardState.WORKING)
    set_card(board_folder, "alpha", CardState.ASKS, "Shall I push?")

    assert main(["board", "list"]) == 0

    assert capsys.readouterr().out == "alpha: asks - Shall I push?\nbeta: working\n"


def test_board_list_without_cards_prints_nothing(board_folder, capsys):
    assert main(["board", "list"]) == 0

    assert capsys.readouterr().out == ""


def test_board_with_a_wrong_helper_folder_fails_with_one_line(monkeypatch, capsys):
    monkeypatch.setenv("JARVIA_HOME", "relative/folder")

    assert main(["board", "list"]) == 1

    assert capsys.readouterr().err.count("\n") == 1

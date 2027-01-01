import json

import pytest

from jarvia.cli import main
from jarvia.connection_wish import CONNECTION_WISH_NAME
from jarvia.session_board import CardState, set_card


@pytest.fixture
def helper(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    return tmp_path


def written_wish(helper):
    return json.loads((helper / CONNECTION_WISH_NAME).read_text())


def test_a_name_that_fits_one_card_writes_the_wish_with_the_card_name(helper, capsys):
    set_card(helper / "board", "alpha-one", CardState.IDLE)
    set_card(helper / "board", "beta", CardState.WORKING)

    assert main(["connect", "Alpha", "one"]) == 0

    assert capsys.readouterr().out == ""
    assert written_wish(helper) == {"session": "alpha-one"}


def test_a_name_that_fits_no_card_names_the_sessions(helper, capsys):
    set_card(helper / "board", "alpha", CardState.IDLE)
    set_card(helper / "board", "beta", CardState.IDLE)

    assert main(["connect", "gamma"]) == 1

    output = capsys.readouterr().out
    assert "gamma" in output
    assert "alpha" in output
    assert "beta" in output
    assert not (helper / CONNECTION_WISH_NAME).exists()


def test_an_empty_board_says_so(helper, capsys):
    assert main(["connect", "alpha"]) == 1

    assert capsys.readouterr().out == "There is no session on the board.\n"


def test_a_name_that_fits_several_cards_names_them(helper, capsys):
    set_card(helper / "board", "alpha one", CardState.IDLE)
    set_card(helper / "board", "alpha-one", CardState.IDLE)

    assert main(["connect", "alpha_one"]) == 1

    output = capsys.readouterr().out
    assert "alpha one" in output
    assert "alpha-one" in output
    assert not (helper / CONNECTION_WISH_NAME).exists()


def test_back_writes_the_wish_to_go_back(helper, capsys):
    assert main(["connect", "back"]) == 0

    assert capsys.readouterr().out == ""
    assert written_wish(helper) == {"session": None}

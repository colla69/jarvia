import json

from jarvia.session_board import (
    Card,
    CardState,
    cards,
    clear_board,
    mark_seen,
    remove_card,
    set_card,
)


def _write_card_file(folder, file_name, session_name, state, changed_at):
    folder.mkdir(exist_ok=True)
    content = {"session": session_name, "state": state, "text": "", "changed_at": changed_at}
    (folder / file_name).write_text(json.dumps(content))


def test_a_card_that_was_set_can_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr("time.time", lambda: 1000.0)

    set_card(tmp_path, "alpha", CardState.ASKS, "Shall I push?")

    assert cards(tmp_path) == [Card("alpha", CardState.ASKS, "Shall I push?", 1000.0)]


def test_setting_a_card_again_replaces_it(tmp_path):
    set_card(tmp_path, "alpha", CardState.WORKING)
    set_card(tmp_path, "alpha", CardState.DONE, "The tests pass.")

    assert [(card.state, card.text) for card in cards(tmp_path)] == [
        (CardState.DONE, "The tests pass.")
    ]


def test_cards_come_by_state_and_then_newest_first(tmp_path):
    _write_card_file(tmp_path, "a.json", "idle one", "idle", 50)
    _write_card_file(tmp_path, "b.json", "done old", "done", 10)
    _write_card_file(tmp_path, "c.json", "done new", "done", 20)
    _write_card_file(tmp_path, "d.json", "working", "working", 5)
    _write_card_file(tmp_path, "e.json", "asks", "asks", 1)

    assert [card.session_name for card in cards(tmp_path)] == [
        "asks",
        "working",
        "done new",
        "done old",
        "idle one",
    ]


def test_mark_seen_adds_idle_cards_removes_unlisted_ones_and_keeps_listed_ones(tmp_path):
    set_card(tmp_path, "alpha", CardState.ASKS, "Shall I push?")
    set_card(tmp_path, "gone", CardState.WORKING)

    mark_seen(tmp_path, ["alpha", "new one"])

    states = {card.session_name: (card.state, card.text) for card in cards(tmp_path)}
    assert states == {
        "alpha": (CardState.ASKS, "Shall I push?"),
        "new one": (CardState.IDLE, ""),
    }


def test_mark_seen_without_names_empties_the_board(tmp_path):
    set_card(tmp_path, "alpha", CardState.WORKING)

    mark_seen(tmp_path, [])

    assert cards(tmp_path) == []


def test_remove_card_takes_only_that_session_off(tmp_path):
    set_card(tmp_path, "alpha", CardState.WORKING)
    set_card(tmp_path, "beta", CardState.WORKING)

    remove_card(tmp_path, "alpha")
    remove_card(tmp_path, "never there")

    assert [card.session_name for card in cards(tmp_path)] == ["beta"]


def test_clear_board_removes_every_card(tmp_path):
    set_card(tmp_path, "alpha", CardState.WORKING)
    set_card(tmp_path, "beta", CardState.DONE, "Done.")

    clear_board(tmp_path)

    assert cards(tmp_path) == []


def test_a_board_that_does_not_exist_is_empty(tmp_path):
    assert cards(tmp_path / "board") == []
    clear_board(tmp_path / "board")


def test_an_unreadable_file_is_left_out_and_logged(tmp_path, caplog):
    set_card(tmp_path, "alpha", CardState.WORKING)
    (tmp_path / "broken.json").write_text("{not json")
    _write_card_file(tmp_path, "odd.json", "odd", "sleeping", 1)

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]
    assert caplog.text.count("board_card_unusable") == 2


def test_a_name_with_a_space_or_a_slash_gets_a_safe_file_name(tmp_path):
    set_card(tmp_path, "../alpha one/x", CardState.WORKING)

    assert [path.name for path in tmp_path.iterdir()] == ["___alpha_one_x.json"]
    assert [card.session_name for card in cards(tmp_path)] == ["../alpha one/x"]

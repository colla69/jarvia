import json

import pytest

from jarvia.local_sessions import LocalSessionWatch
from jarvia.session_board import (
    Card,
    CardState,
    LocalActivity,
    LocalSession,
    cards,
    clear_board,
    mark_local_seen,
    mark_seen,
    remove_card,
    set_card,
)


def _write_card_file(folder, file_name, session_name, state, changed_at):
    folder.mkdir(exist_ok=True)
    content = {"session": session_name, "state": state, "text": "", "changed_at": changed_at}
    (folder / file_name).write_text(json.dumps(content))


def _quiet(names):
    return [LocalSession(name, f"/work/{name}", LocalActivity.QUIET) for name in names]


def _card_after_a_look(folder, activity):
    mark_local_seen(folder, [LocalSession("alpha", "/work/alpha", activity)], [])
    [card] = cards(folder)
    return (card.state, card.text)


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


def test_clear_board_forgets_the_last_sessions_of_this_machine(tmp_path):
    mark_local_seen(tmp_path, _quiet(["alpha"]), [])

    clear_board(tmp_path)
    set_card(tmp_path, "alpha", CardState.WORKING)
    mark_local_seen(tmp_path, [], [])

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_clear_board_removes_the_own_sessions_file(tmp_path):
    mark_local_seen(tmp_path, [], ["router"])

    clear_board(tmp_path)

    assert not (tmp_path / "own-sessions.list").exists()


def test_mark_local_seen_adds_a_new_session_as_idle(tmp_path):
    mark_local_seen(tmp_path, _quiet(["alpha", "beta"]), [])

    states = {card.session_name: (card.state, card.text) for card in cards(tmp_path)}
    assert states == {"alpha": (CardState.IDLE, ""), "beta": (CardState.IDLE, "")}


def test_mark_local_seen_removes_only_a_session_it_listed_before(tmp_path):
    set_card(tmp_path, "other machine", CardState.WORKING)
    mark_local_seen(tmp_path, _quiet(["alpha", "beta"]), [])

    mark_local_seen(tmp_path, _quiet(["beta"]), [])

    assert sorted(card.session_name for card in cards(tmp_path)) == ["beta", "other machine"]


def test_mark_local_seen_keeps_the_state_and_text_of_a_card(tmp_path):
    set_card(tmp_path, "alpha", CardState.ASKS, "Shall I push?")

    mark_local_seen(tmp_path, _quiet(["Alpha"]), [])
    mark_local_seen(tmp_path, _quiet(["alpha"]), [])

    assert [(card.session_name, card.state, card.text) for card in cards(tmp_path)] == [
        ("alpha", CardState.ASKS, "Shall I push?")
    ]


def test_a_busy_session_gets_a_working_card(tmp_path):
    set_card(tmp_path, "alpha", CardState.DONE, "The tests pass.")

    assert _card_after_a_look(tmp_path, LocalActivity.BUSY) == (CardState.WORKING, "")


def test_a_quiet_session_with_a_working_card_turns_idle(tmp_path):
    set_card(tmp_path, "alpha", CardState.WORKING)

    assert _card_after_a_look(tmp_path, LocalActivity.QUIET) == (CardState.IDLE, "")


def test_a_quiet_session_keeps_a_question_of_the_helper(tmp_path):
    set_card(tmp_path, "alpha", CardState.ASKS, "Shall I push?")

    assert _card_after_a_look(tmp_path, LocalActivity.QUIET) == (CardState.ASKS, "Shall I push?")


def test_an_asks_card_without_a_text_turns_idle_when_the_session_is_quiet(tmp_path):
    set_card(tmp_path, "alpha", CardState.ASKS)

    assert _card_after_a_look(tmp_path, LocalActivity.QUIET) == (CardState.IDLE, "")


def test_a_quiet_session_keeps_a_done_card(tmp_path):
    set_card(tmp_path, "alpha", CardState.DONE, "The tests pass.")

    assert _card_after_a_look(tmp_path, LocalActivity.QUIET) == (
        CardState.DONE,
        "The tests pass.",
    )


@pytest.mark.parametrize(
    ("state", "activity"),
    [
        (CardState.WORKING, LocalActivity.BUSY),
        (CardState.IDLE, LocalActivity.QUIET),
    ],
)
def test_an_unchanged_card_keeps_its_time(tmp_path, monkeypatch, state, activity):
    monkeypatch.setattr("time.time", lambda: 1000.0)
    set_card(tmp_path, "alpha", state)
    monkeypatch.setattr("time.time", lambda: 2000.0)

    mark_local_seen(tmp_path, [LocalSession("alpha", "/work/alpha", activity)], [])

    assert [card.changed_at for card in cards(tmp_path)] == [1000.0]


def test_board_seen_adds_no_card_for_a_background_session_that_is_not_shown(tmp_path):
    old_background = LocalSession("beta", "/work/beta", LocalActivity.QUIET, is_shown=False)
    LocalSessionWatch(
        lambda: [*_quiet(["alpha"]), old_background], tmp_path, 60, own_folders=()
    ).look_once()

    mark_seen(tmp_path, ["alpha", "beta"])

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_mark_local_seen_removes_the_card_of_an_own_session(tmp_path):
    set_card(tmp_path, "tmp-6f", CardState.IDLE)

    mark_local_seen(tmp_path, _quiet(["alpha"]), ["tmp-6f"])

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_mark_seen_gives_an_own_session_no_card(tmp_path):
    mark_local_seen(tmp_path, _quiet(["alpha"]), ["tmp-6f"])
    set_card(tmp_path, "Tmp 6f", CardState.IDLE)

    mark_seen(tmp_path, ["alpha", "TMP-6F", "other machine"])

    assert sorted(card.session_name for card in cards(tmp_path)) == ["alpha", "other machine"]


def test_the_list_of_this_machine_is_no_card(tmp_path):
    mark_local_seen(tmp_path, _quiet(["alpha"]), [])

    assert (tmp_path / "local-sessions.list").read_text() == "alpha\n"
    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_mark_seen_keeps_a_local_session_that_the_helper_did_not_name(tmp_path):
    mark_local_seen(tmp_path, _quiet(["alpha"]), [])

    mark_seen(tmp_path, ["other machine"])

    assert sorted(card.session_name for card in cards(tmp_path)) == ["alpha", "other machine"]


def test_mark_seen_still_removes_a_session_of_another_machine_that_is_gone(tmp_path):
    mark_local_seen(tmp_path, _quiet(["alpha"]), [])
    mark_seen(tmp_path, ["alpha", "other machine"])

    mark_seen(tmp_path, ["alpha"])

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_mark_seen_compares_names_like_spoken_names(tmp_path):
    set_card(tmp_path, "alpha one", CardState.ASKS, "Shall I push?")

    mark_seen(tmp_path, ["Alpha-One"])

    assert [(card.session_name, card.text) for card in cards(tmp_path)] == [
        ("alpha one", "Shall I push?")
    ]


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

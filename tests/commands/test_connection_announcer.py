from jarvia.commands._conversation import ConnectionAnnouncer
from jarvia.connection import Connection
from jarvia.session_board import CardState, remove_card, set_card


def inbox_texts(helper):
    return [path.read_text() for path in sorted((helper / "notices").glob("*.txt"))]


def connection_with_announcer(helper):
    connection = Connection()
    connection.on_changed(ConnectionAnnouncer(helper, "boss").announce)
    return connection


def test_connecting_puts_the_sentence_into_the_inbox(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    connection = connection_with_announcer(tmp_path)

    connection.connect("alpha")

    assert inbox_texts(tmp_path) == ["Connected, boss."]


def test_going_back_puts_the_sentence_into_the_inbox(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    connection = connection_with_announcer(tmp_path)
    connection.connect("alpha")

    connection.back()

    assert inbox_texts(tmp_path) == ["Connected, boss.", "Back with me, boss."]


def test_a_session_that_left_the_board_is_named(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    connection = connection_with_announcer(tmp_path)
    connection.connect("alpha")
    remove_card(tmp_path / "board", "alpha")

    connection.back()

    assert inbox_texts(tmp_path)[-1] == "alpha is gone. Back with me, boss."


def test_an_announcer_that_starts_late_still_names_the_gone_session(tmp_path):
    connection = Connection()
    connection.connect("alpha")
    announcer = ConnectionAnnouncer(tmp_path, "boss")
    connection.on_changed(announcer.announce)
    announcer.start_from(connection.connected_to)

    connection.back()

    assert inbox_texts(tmp_path) == ["alpha is gone. Back with me, boss."]

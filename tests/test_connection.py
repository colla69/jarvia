import json

from fakes import FakeBrain
from jarvia.connection import ConnectedBrain, Connection
from jarvia.connection_wish import (
    CONNECTION_WISH_NAME,
    ConnectionWishes,
    wish_back,
    wish_connection,
)
from jarvia.session_board import CardState, remove_card, set_card


def changes_of(connection):
    """The session names that the callbacks of the connection get, in order."""
    changes = []
    connection.on_changed(lambda session_name, by_owner: changes.append(session_name))
    return changes


def test_a_new_connection_is_connected_to_nothing():
    assert Connection().connected_to is None


def test_connect_and_back_change_the_session_and_tell_each_callback():
    connection = Connection()
    first_changes = changes_of(connection)
    second_changes = changes_of(connection)

    connection.connect("alpha")
    assert connection.connected_to == "alpha"
    connection.back()

    assert connection.connected_to is None
    assert first_changes == ["alpha", None]
    assert second_changes == ["alpha", None]


def test_each_callback_learns_whether_the_owner_changed_it_in_the_window():
    connection = Connection()
    calls = []
    connection.on_changed(lambda *arguments: calls.append(arguments))

    connection.connect("alpha", said_by_owner_in_window=True)
    connection.connect("beta")
    connection.back(said_by_owner_in_window=True)

    assert calls == [("alpha", True), ("beta", False), (None, True)]


def test_connecting_twice_to_the_same_session_does_nothing():
    connection = Connection()
    changes = changes_of(connection)

    connection.connect("alpha")
    connection.connect("alpha")

    assert changes == ["alpha"]


def test_back_without_a_connection_does_nothing():
    connection = Connection()
    changes = changes_of(connection)

    connection.back()

    assert changes == []


def test_a_callback_can_read_the_new_session():
    connection = Connection()
    seen = []
    connection.on_changed(lambda name, by_owner: seen.append(connection.connected_to))

    connection.connect("beta")

    assert seen == ["beta"]


def test_the_connected_brain_passes_a_line_on_unchanged_without_a_connection():
    brain = FakeBrain([["It is done."]])

    answer = list(ConnectedBrain(brain, Connection()).ask("How is the build?"))

    assert answer == ["It is done."]
    assert brain.questions == ["How is the build?"]


def test_the_connected_brain_puts_the_session_in_front_of_the_line():
    brain = FakeBrain([["Sent."]])
    connection = Connection()
    connection.connect("alpha one")

    list(ConnectedBrain(brain, connection).ask("Run the tests."))

    assert brain.questions == ["[to session alpha one] Run the tests."]


def test_after_the_wish_one_line_goes_to_jarvia_and_the_next_to_the_session():
    brain = FakeBrain([["It is late."], ["Sent."]])
    connection = Connection()
    connection.connect("alpha")
    connected_brain = ConnectedBrain(brain, connection)

    connection.next_line_is_for_jarvia()
    list(connected_brain.ask("How late is it?"))
    list(connected_brain.ask("Run the tests."))

    assert brain.questions == ["How late is it?", "[to session alpha] Run the tests."]
    assert connection.connected_to == "alpha"


def test_a_wish_is_written_as_one_file(tmp_path):
    wish_connection(tmp_path, "alpha")

    assert json.loads((tmp_path / CONNECTION_WISH_NAME).read_text()) == {"session": "alpha"}
    assert [path.name for path in tmp_path.iterdir()] == [CONNECTION_WISH_NAME]


def test_a_wish_to_connect_is_taken_once(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    connection = Connection()
    changes = changes_of(connection)
    wishes = ConnectionWishes(tmp_path, connection)

    wish_connection(tmp_path, "alpha")
    wishes.look_once()
    wishes.look_once()

    assert changes == ["alpha"]
    assert not (tmp_path / CONNECTION_WISH_NAME).exists()


def test_a_wish_to_go_back_ends_the_connection(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    connection = Connection()
    connection.connect("alpha")
    wishes = ConnectionWishes(tmp_path, connection)

    wish_back(tmp_path)
    wishes.look_once()

    assert connection.connected_to is None


def test_a_connected_session_without_a_card_leads_back(tmp_path):
    board_folder = tmp_path / "board"
    set_card(board_folder, "alpha", CardState.IDLE)
    connection = Connection()
    connection.connect("alpha")
    wishes = ConnectionWishes(tmp_path, connection)
    wishes.look_once()
    assert connection.connected_to == "alpha"

    remove_card(board_folder, "alpha")
    wishes.look_once()

    assert connection.connected_to is None


def test_an_unusable_wish_is_removed_and_changes_nothing(tmp_path):
    (tmp_path / CONNECTION_WISH_NAME).write_text("not json")
    connection = Connection()

    ConnectionWishes(tmp_path, connection).look_once()

    assert connection.connected_to is None
    assert not (tmp_path / CONNECTION_WISH_NAME).exists()


def test_a_wish_from_before_the_start_is_dropped(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    wish_connection(tmp_path, "alpha")
    connection = Connection()
    wishes = ConnectionWishes(tmp_path, connection)

    wishes.start()
    wishes.stop()

    assert not (tmp_path / CONNECTION_WISH_NAME).exists()
    assert connection.connected_to is None


def test_an_answer_for_a_session_reaches_the_brain_directly_while_connected():
    brain = FakeBrain([["Passed on."]])
    connection = Connection()
    connection.connect("alpha")

    list(ConnectedBrain(brain, connection).ask("Answer for beta: yes"))

    assert brain.questions == ["Answer for beta: yes"]


def test_a_wish_written_after_the_last_look_is_taken_at_the_next(tmp_path):
    board_folder = tmp_path / "board"
    set_card(board_folder, "alpha", CardState.IDLE)
    set_card(board_folder, "beta", CardState.IDLE)
    connection = Connection()
    wishes = ConnectionWishes(tmp_path, connection)

    wish_connection(tmp_path, "alpha")
    wishes.look_once()
    wish_connection(tmp_path, "beta")
    wishes.look_once()

    assert connection.connected_to == "beta"
    assert [path.name for path in tmp_path.iterdir()] == ["board"]

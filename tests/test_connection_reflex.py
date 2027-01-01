from fakes import FakeBrain, FakeRouter
from jarvia.connection import ConnectedBrain, Connection, answer_line
from jarvia.connection_reflex import ConnectionReflex
from jarvia.router import Route


def connected_reflex(routes):
    connection = Connection()
    connection.connect("alpha")
    router = FakeRouter(routes)
    reflex = ConnectionReflex(connection, router, lambda: ["alpha", "beta"])
    return reflex, connection, router


def test_without_a_connection_the_router_is_never_asked():
    router = FakeRouter([Route("back")])
    reflex = ConnectionReflex(Connection(), router, lambda: ["alpha"])

    assert reflex.handle("go back to Jarvia") is False
    assert router.questions == []


def test_a_line_for_the_session_is_left_to_the_brain():
    reflex, connection, router = connected_reflex([Route("session")])

    assert reflex.handle("run the tests again") is False
    assert connection.connected_to == "alpha"
    assert router.questions == [("run the tests again", "alpha", ["alpha", "beta"])]


def test_back_ends_the_connection():
    reflex, connection, _ = connected_reflex([Route("back")])

    assert reflex.handle("go back to Jarvia") is True
    assert connection.connected_to is None


def test_connect_connects_to_the_other_session():
    reflex, connection, _ = connected_reflex([Route("connect", "beta")])

    assert reflex.handle("now connect me to beta") is True
    assert connection.connected_to == "beta"


def test_jarvia_sends_this_one_line_to_jarvia_and_keeps_the_connection():
    reflex, connection, _ = connected_reflex([Route("jarvia")])
    brain = FakeBrain([["It is late."], ["Sent."]])
    connected_brain = ConnectedBrain(brain, connection)

    assert reflex.handle("Jarvia, how late is it?") is False
    list(connected_brain.ask("Jarvia, how late is it?"))
    list(connected_brain.ask("run the tests"))

    assert connection.connected_to == "alpha"
    assert brain.questions == ["Jarvia, how late is it?", "[to session alpha] run the tests"]


def test_an_answer_to_a_session_is_never_sorted():
    reflex, _, router = connected_reflex([Route("back")])

    assert reflex.handle(answer_line("beta", "yes")) is False
    assert router.questions == []

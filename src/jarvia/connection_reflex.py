"""While the owner is connected, the router decides where each line goes."""

from collections.abc import Callable, Sequence

from jarvia.connection import Connection, is_for_the_connection
from jarvia.router import BACK, CONNECT, JARVIA, SESSION, Route, Router


class ConnectionReflex:
    """Ends or changes the connection when the owner asks for it in their own words.

    Without a connection, the router is never asked. A line that stays for the session, or
    one that goes to Jarvia itself, is left to the brain.

    Example:
        reflex = ConnectionReflex(connection, router, lambda: ["alpha", "beta"])
        reflex.handle("go back to Jarvia")  # True, and the connection has ended
    """

    def __init__(
        self,
        connection: Connection,
        router: Router,
        session_names: Callable[[], Sequence[str]],
    ) -> None:
        self._connection = connection
        self._router = router
        self._session_names = session_names
        self._handlers: dict[str, Callable[[Route], bool]] = {
            SESSION: self._leave_to_the_session,
            BACK: self._go_back,
            CONNECT: self._connect,
            JARVIA: self._leave_to_jarvia,
        }

    def handle(self, utterance: str) -> bool:
        connected_to = self._connection.connected_to
        # An answer to a session's question finds its session by itself.
        if connected_to is None or not is_for_the_connection(utterance):
            return False
        route = self._router.route(utterance, connected_to, self._session_names())
        return self._handlers[route.name](route)

    def _leave_to_the_session(self, route: Route) -> bool:
        return False

    def _go_back(self, route: Route) -> bool:
        self._connection.back()
        return True

    def _connect(self, route: Route) -> bool:
        self._connection.connect(route.argument)
        return True

    def _leave_to_jarvia(self, route: Route) -> bool:
        self._connection.next_line_is_for_jarvia()
        return False

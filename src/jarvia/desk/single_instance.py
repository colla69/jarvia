"""One Jarvia per user: the running one listens on a local socket, and others knock on it.

The socket is one of the operating system for local processes, not a network port. Each
connection to it is a request to show the window, so it carries no message.
"""

import logging
import os
from collections.abc import Callable

from PySide6.QtNetwork import QLocalServer, QLocalSocket

CONNECT_TIMEOUT_MILLISECONDS = 1000

logger = logging.getLogger(__name__)


def instance_name() -> str:
    """The name of the socket. It holds the user's id, so two users on one machine do not meet."""
    return f"jarvia-{os.getuid()}"


def ask_running_jarvia_to_show(name: str) -> bool:
    """Ask the Jarvia that listens on `name` to show its window. Return False when none runs."""
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(CONNECT_TIMEOUT_MILLISECONDS):
        return False
    socket.disconnectFromServer()
    return True


class ShowRequests:
    """Listens on `name` and calls `show_window` for each Jarvia that knocks.

    A socket on `name` that nobody answers belongs to a Jarvia that died, and it is
    replaced. When a Jarvia answers, its socket stays, and this one does not listen.
    """

    def __init__(self, name: str, show_window: Callable[[], None]) -> None:
        self._show_window = show_window
        self._server = QLocalServer()
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._answer_connections)
        # With a socket option set, `listen` replaces any socket on `name`, even a live one.
        if ask_running_jarvia_to_show(name):
            logger.warning("show_requests_not_heard", extra={"reason": "another Jarvia runs"})
            return
        QLocalServer.removeServer(name)
        if not self._server.listen(name):
            reason = self._server.errorString()
            logger.warning("show_requests_not_heard", extra={"reason": reason})

    @property
    def is_listening(self) -> bool:
        return self._server.isListening()

    def close(self) -> None:
        self._server.close()

    def _answer_connections(self) -> None:
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            connection.disconnectFromServer()
            connection.deleteLater()
            self._show_window()

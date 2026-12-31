import os
import socket
import time
import uuid

import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtNetwork = pytest.importorskip("PySide6.QtNetwork", exc_type=ImportError)

from PySide6.QtCore import QCoreApplication, QDir  # noqa: E402

from jarvia.desk.single_instance import (  # noqa: E402
    ShowRequests,
    ask_running_jarvia_to_show,
    instance_name,
)

WAIT_SECONDS = 2


@pytest.fixture(scope="module")
def application():
    """The tests of the window need a QApplication, so make one of those when Qt can draw."""
    existing = QCoreApplication.instance()
    if existing is not None:
        return existing
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return QCoreApplication([])
    return QApplication([])


@pytest.fixture
def name():
    return f"jarvia-test-{uuid.uuid4().hex[:12]}"


def wait_until(condition):
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, "nothing happened in time"
        QCoreApplication.processEvents()
        time.sleep(0.01)


def test_the_name_holds_the_user_id():
    assert instance_name() == f"jarvia-{os.getuid()}"


def test_a_running_jarvia_shows_its_window_when_another_asks(application, name):
    shown = []
    requests = ShowRequests(name, lambda: shown.append(True))

    assert ask_running_jarvia_to_show(name)

    wait_until(lambda: shown == [True])
    requests.close()


def test_asking_finds_no_jarvia_when_none_runs(application, name):
    assert not ask_running_jarvia_to_show(name)


def test_asking_finds_no_jarvia_after_it_closed(application, name):
    requests = ShowRequests(name, lambda: None)
    requests.close()

    assert not ask_running_jarvia_to_show(name)


def test_a_socket_left_by_a_jarvia_that_died_is_replaced(application, name):
    leftover_path = os.path.join(QDir.tempPath(), name)
    leftover = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    leftover.bind(leftover_path)
    leftover.close()
    assert os.path.exists(leftover_path)
    assert not ask_running_jarvia_to_show(name)
    shown = []

    requests = ShowRequests(name, lambda: shown.append(True))

    assert requests.is_listening
    assert ask_running_jarvia_to_show(name)
    wait_until(lambda: shown == [True])
    requests.close()


def test_a_second_jarvia_leaves_the_socket_of_a_running_one(application, name):
    shown = []
    first = ShowRequests(name, lambda: shown.append("first"))

    second = ShowRequests(name, lambda: shown.append("second"))

    assert not second.is_listening
    assert ask_running_jarvia_to_show(name)
    wait_until(lambda: len(shown) == 2)
    assert shown == ["first", "first"]
    first.close()
    second.close()

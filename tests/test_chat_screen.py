import threading
import time

import pytest
from prompt_toolkit.application.current import get_app_or_none
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from jarvia.chat_screen import ChatScreen

CTRL_C = "\x03"
CTRL_D = "\x04"


class RecordingOutput(DummyOutput):
    """Keeps the text written to the screen, without the codes that move the cursor."""

    def __init__(self) -> None:
        self._written: list[str] = []
        self._lock = threading.Lock()

    def write(self, data: str) -> None:
        with self._lock:
            self._written.append(data)

    def text(self) -> str:
        with self._lock:
            return "".join(self._written).replace("\r", "")

    def forget(self) -> None:
        with self._lock:
            self._written.clear()


@pytest.fixture
def keyboard():
    with create_pipe_input() as pipe_input:
        yield pipe_input


@pytest.fixture
def screen_output():
    return RecordingOutput()


@pytest.fixture
def screen(keyboard, screen_output):
    return ChatScreen("Jarvia", input=keyboard, output=screen_output)


def test_returns_the_typed_line(screen, keyboard):
    keyboard.send_text("which sessions are running?\n")

    assert screen.next_utterance() == "which sessions are running?"


def test_shows_the_owner_prompt(screen, keyboard, screen_output):
    keyboard.send_text("hello\n")

    screen.next_utterance()

    assert "You: " in screen_output.text()


def test_puts_the_name_before_each_line_and_no_empty_line_inside_an_answer(
    screen, keyboard, screen_output
):
    keyboard.send_text("which sessions are running?\n")
    screen.next_utterance()
    screen_output.forget()

    screen.say("One moment, sir.")
    screen.say("There are three: alpha, beta and gamma.")

    assert screen_output.text() == (
        "\nJarvia: One moment, sir.\nJarvia: There are three: alpha, beta and gamma.\n"
    )


def test_puts_one_empty_line_between_an_answer_and_the_next_prompt(screen, keyboard, screen_output):
    keyboard.send_text("hello\n")
    screen.next_utterance()
    screen.say("Good evening.")
    screen_output.forget()
    keyboard.send_text("thanks\n")

    screen.next_utterance()

    written = screen_output.text()
    assert written.startswith("\n")
    assert not written.startswith("\n\n")


def test_puts_no_empty_line_before_the_first_prompt(screen, keyboard, screen_output):
    keyboard.send_text("hello\n")

    screen.next_utterance()

    assert not screen_output.text().startswith("\n")


def test_starts_an_opening_answer_without_an_empty_line(screen, screen_output):
    screen.say("Good evening.")

    assert screen_output.text() == "Jarvia: Good evening.\n"


def test_shows_a_notice_from_another_thread_as_a_block_and_keeps_the_typed_text(
    screen, keyboard, screen_output
):
    screen.say("Good evening.")
    notice_is_shown = threading.Event()

    def type_and_receive_a_notice() -> None:
        _wait_until_the_prompt_runs()
        keyboard.send_text("which sess")
        screen.say("The build has finished.")
        _wait_until(lambda: "The build has finished." in screen_output.text())
        notice_is_shown.set()
        keyboard.send_text("ions are running?\n")

    other_thread = threading.Thread(target=type_and_receive_a_notice)
    other_thread.start()
    typed = screen.next_utterance()
    other_thread.join(timeout=5)

    assert notice_is_shown.is_set()
    assert typed == "which sessions are running?"
    # The empty line after the answer stands before the prompt, so it is also above the notice.
    written = screen_output.text()
    assert written.startswith("Jarvia: Good evening.\n\n")
    assert "Jarvia: The build has finished.\n\n" in written


@pytest.mark.parametrize("key", [CTRL_D, CTRL_C])
def test_returns_none_at_the_end_of_input(screen, keyboard, key):
    keyboard.send_text(key)

    assert screen.next_utterance() is None


def test_shows_the_waiting_lines_below_the_prompt(keyboard, screen_output):
    screen = ChatScreen(
        "Jarvia",
        input=keyboard,
        output=screen_output,
        waiting_lines=lambda: ["Waiting for alpha, 3 min"],
    )
    keyboard.send_text("hello\n")

    screen.next_utterance()

    assert "Waiting for alpha, 3 min" in screen_output.text()


def test_shows_no_waiting_line_without_a_wait(keyboard, screen_output):
    screen = ChatScreen("Jarvia", input=keyboard, output=screen_output, waiting_lines=lambda: [])
    keyboard.send_text("hello\n")

    screen.next_utterance()

    assert "Waiting for" not in screen_output.text()


def _wait_until_the_prompt_runs() -> None:
    _wait_until(lambda: (app := get_app_or_none()) is not None and app.is_running)


def _wait_until(condition, timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("waited too long")
        time.sleep(0.01)

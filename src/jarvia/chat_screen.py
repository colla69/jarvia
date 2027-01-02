"""A chat in a terminal, with a block for each speaker and the owner's prompt at the bottom."""

import threading
from collections.abc import Callable

from prompt_toolkit import PromptSession, print_formatted_text
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.input import Input
from prompt_toolkit.output import Output
from prompt_toolkit.patch_stdout import patch_stdout
from prompt_toolkit.styles import Style

from jarvia.mood import Mood

OWNER_NAME = "You"

# Only the names are coloured. The texts keep the terminal's default colour. The toolbar is
# not shown in reverse, so without a wait it is an empty line and not a bar.
CHAT_STYLE = Style.from_dict(
    {"owner": "ansicyan bold", "jarvia": "ansimagenta bold", "bottom-toolbar": "noreverse"}
)

# The waiting lines change by the minute, so a new drawing every few seconds is enough.
WAITING_LINES_REFRESH_SECONDS = 5


class ChatScreen:
    """The listener and the speaker of a chat in a terminal.

    The owner types after `You: `. Each line that Jarvia says starts with its name. An empty
    line stands between the owner's line and the answer, and between the answer and the next
    prompt. A line said while the owner types appears above the prompt, as a block of its own,
    and the prompt keeps the text typed so far. `say` can be called from any thread.

    Example:
        screen = ChatScreen("Jarvia")
        question = screen.next_utterance()
        screen.say("There are three: alpha, beta and gamma.")
    """

    def __init__(
        self,
        name: str,
        *,
        input: Input | None = None,
        output: Output | None = None,
        waiting_lines: Callable[[], list[str]] | None = None,
    ) -> None:
        """`waiting_lines` gives the lines below the prompt, such as `Waiting for alpha, 3 min`."""
        self._name = name
        self._session: PromptSession[str] = PromptSession(
            input=input,
            output=output,
            style=CHAT_STYLE,
            bottom_toolbar=None if waiting_lines is None else lambda: "\n".join(waiting_lines()),
            refresh_interval=0 if waiting_lines is None else WAITING_LINES_REFRESH_SECONDS,
        )
        self._state_lock = threading.Lock()
        self._prompt_is_waiting = False
        # What the screen shows last: "gap" (an empty line or nothing yet), "owner" or "jarvia".
        self._last_on_screen = "gap"

    def next_utterance(self) -> str | None:
        with self._state_lock:
            if self._last_on_screen == "jarvia":
                self._print_empty_line()
            self._last_on_screen = "gap"
            self._prompt_is_waiting = True
        try:
            with patch_stdout():
                return self._session.prompt(_owner_prompt())
        except (EOFError, KeyboardInterrupt):
            return None
        finally:
            with self._state_lock:
                self._prompt_is_waiting = False
                self._last_on_screen = "owner"

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """The screen shows the text. The mood does not show."""
        with self._state_lock:
            if self._prompt_is_waiting:
                self._say_as_notice(text)
            else:
                self._say_as_part_of_the_answer(text)

    def _say_as_notice(self, text: str) -> None:
        empty_lines_before = 0 if self._last_on_screen == "gap" else 1
        self._print_line_of_jarvia(text, empty_lines_before, empty_lines_after=1)
        self._last_on_screen = "gap"

    def _say_as_part_of_the_answer(self, text: str) -> None:
        empty_lines_before = 1 if self._last_on_screen == "owner" else 0
        self._print_line_of_jarvia(text, empty_lines_before, empty_lines_after=0)
        self._last_on_screen = "jarvia"

    def _print_line_of_jarvia(
        self, text: str, empty_lines_before: int, empty_lines_after: int
    ) -> None:
        # One print for the whole block, so a new drawing of the prompt cannot split it.
        before = "\n" * empty_lines_before
        after = "\n" * empty_lines_after
        self._print(
            FormattedText([("", before), ("class:jarvia", self._name), ("", f": {text}{after}")])
        )

    def _print_empty_line(self) -> None:
        self._print(FormattedText([]))

    def _print(self, line: FormattedText) -> None:
        # While the prompt runs, prompt_toolkit prints the line above it and draws the prompt
        # again below, with the text typed so far.
        print_formatted_text(line, style=CHAT_STYLE, output=self._session.output)


def _owner_prompt() -> FormattedText:
    return FormattedText([("class:owner", OWNER_NAME), ("", ": ")])

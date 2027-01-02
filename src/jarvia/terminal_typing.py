"""Types `/model` and `/effort` into a Claude Code session that runs in a terminal of this machine.

Claude Code has no command that changes the model of another running session. In its own
terminal it has `/model` and `/effort`, so Jarvia types them there, as the owner would. It types
only into the one tab that the process of the session belongs to, and only while the session
waits with an empty input line. It looks twice: once to find the tab, and again right before
the first key.

    typing = SessionTyping(lambda: read_running_sessions("claude"), terminals_of_this_system())
    line = typing.change("alpha", BrainChoice("sonnet", "high"))
"""

import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from jarvia.claude_brain import BrainChoice
from jarvia.local_sessions import RunningSession
from jarvia.settings.brain import EFFORT_LEVELS, is_usable_model

# Claude Code needs a moment to run one command and to empty its input line for the next.
SECONDS_BETWEEN_COMMANDS = 1.5


class TypingRefused(Exception):
    """Why Jarvia typed nothing into the session, in one sentence for the owner."""


@dataclass(frozen=True)
class TerminalTab:
    """One tab of a terminal program, as the system names the program and the tab."""

    terminal: str
    tab: str


class Terminals(Protocol):
    """What one system offers. `jarvia.terminal_konsole` holds the one for Konsole on Linux."""

    def tab_of(self, process_id: int) -> TerminalTab:
        """The one tab that the process runs in. Raises `TypingRefused` for none or several."""
        ...

    def input_line(self, tab: TerminalTab) -> str | None:
        """The text in the input line of Claude Code, or None when the tab shows none."""
        ...

    def send_line(self, tab: TerminalTab, text: str) -> None:
        """Type the text and then Enter into the tab. The focus of the desktop stays."""
        ...


def can_type_on_this_system() -> bool:
    return sys.platform == "linux"


def terminals_of_this_system() -> Terminals:
    if can_type_on_this_system():
        from jarvia.terminal_konsole import KonsoleTerminals

        return KonsoleTerminals()
    raise TypingRefused(
        "On this system I cannot type into a terminal yet, only into Konsole on Linux."
    )


def slash_commands(choice: BrainChoice) -> list[str]:
    """The commands to type for the choice, after the same checks as for a new session."""
    if not is_usable_model(choice.model):
        raise TypingRefused(
            f"I cannot use the model {choice.model}. A model name holds only letters, digits, "
            "'.', '-', '_', '[' and ']', and does not start with '-'."
        )
    if choice.effort and choice.effort not in EFFORT_LEVELS:
        raise TypingRefused(
            f"The effort is one of {', '.join(EFFORT_LEVELS)}, not {choice.effort}."
        )
    commands = []
    if choice.model:
        commands.append(f"/model {choice.model}")
    if choice.effort:
        commands.append(f"/effort {choice.effort}")
    if not commands:
        raise TypingRefused("Name a model or an effort.")
    return commands


class SessionTyping:
    def __init__(
        self,
        read_sessions: Callable[[], list[RunningSession] | None],
        terminals: Terminals,
        refuse_when_stopped: Callable[[], None] = lambda: None,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        """`refuse_when_stopped` raises when the owner stopped the screen work."""
        self._read_sessions = read_sessions
        self._terminals = terminals
        self._refuse_when_stopped = refuse_when_stopped
        self._pause = pause

    def change(self, session_name: str, choice: BrainChoice) -> str:
        """Type the commands for the choice into the session, and give the line to say."""
        commands = slash_commands(choice)
        typed: list[str] = []
        for command in commands:
            if typed:
                self._pause(SECONDS_BETWEEN_COMMANDS)
            try:
                self._type_one(session_name, command)
            except TypingRefused as refusal:
                if not typed:
                    raise
                return f"I typed {typed[0]} into {session_name}, but not {command}: {refusal}"
            typed.append(command)
        return (
            f"I typed {' and '.join(typed)} into {session_name}. "
            "Its next answer shows whether the change worked."
        )

    def runs_in_terminal(self, session_name: str) -> bool:
        """True when exactly one session of this machine has the name, in one tab of a terminal.

        It does not look whether the session waits, as that changes from one moment to the next.
        """
        try:
            process_id = self._session(session_name).process_id
            if process_id is None:
                return False
            self._terminals.tab_of(process_id)
        except TypingRefused:
            return False
        return True

    def _type_one(self, session_name: str, command: str) -> None:
        tab = self._ready_tab(session_name)
        tab_right_before_the_first_key = self._ready_tab(session_name)
        if tab_right_before_the_first_key != tab:
            raise TypingRefused(f"The tab of {session_name} changed while I looked.")
        self._refuse_when_stopped()
        self._terminals.send_line(tab, command)

    def _ready_tab(self, session_name: str) -> TerminalTab:
        session = self._session(session_name)
        if session.process_id is None:
            raise TypingRefused(
                f"{session_name} runs in no terminal of this machine, so I typed nothing. "
                "Change its model in the Claude app."
            )
        if not session.is_idle:
            raise TypingRefused(
                f"{session_name} works or asks something, so I typed nothing. "
                "Ask again when it waits."
            )
        tab = self._terminals.tab_of(session.process_id)
        line = self._terminals.input_line(tab)
        if line is None:
            raise TypingRefused(
                f"I see no empty input line in the tab of {session_name}, so I typed nothing."
            )
        if line.strip():
            raise TypingRefused(f"The input line of {session_name} holds text. I typed nothing.")
        return tab

    def _session(self, session_name: str) -> RunningSession:
        sessions = self._read_sessions()
        if sessions is None:
            raise TypingRefused("I cannot read the sessions of this machine, so I typed nothing.")
        wanted = session_name.casefold()
        matches = [session for session in sessions if session.name.casefold() == wanted]
        if not matches:
            raise TypingRefused(f"No session on this machine is called {session_name}.")
        if len(matches) > 1:
            raise TypingRefused(f"Several sessions are called {session_name}, so I typed nothing.")
        return matches[0]

"""The tabs of Konsole on Linux, reached through its D-Bus: the `Terminals` of
`jarvia.terminal_typing`.

Jarvia goes from the process of the session up to the Konsole process, and asks that Konsole
which of its tabs has the process group of the session in front. The title of a tab is no proof, so it is never
read. The text goes straight into that tab with `sendText`, so no key reaches another window and
the focus of the desktop does not move.
"""

import re
import subprocess
import time
from collections.abc import Callable

from jarvia.terminal_typing import TerminalTab, TypingRefused

_QDBUS = "qdbus6"
_KONSOLE_PROCESS_NAME = "konsole"
_TAB_PATH = re.compile(r"/Sessions/\d+")
_SECONDS_FOR_ONE_CALL = 5
# Claude Code reads text that arrives at once as a paste, and Enter within a paste as a new line.
_SECONDS_BEFORE_ENTER = 0.3
_MOST_PARENTS = 64
# The first character of the input line of Claude Code, with or without the frame around it.
_PROMPT_MARKS = (">", "❯")
_FRAME_CHARACTERS = "│┃| "
_PLACEHOLDER = re.compile(r'Try ".*"')


class KonsoleTerminals:
    def __init__(
        self,
        run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        self._run = run
        self._pause = pause

    def tab_of(self, process_id: int) -> TerminalTab:
        chain = self._process_chain(process_id)
        konsoles = [pid for pid, name in chain if name == _KONSOLE_PROCESS_NAME]
        if not konsoles:
            raise TypingRefused(
                "The session does not run in Konsole, the only terminal that I can type into."
            )
        service = f"org.kde.konsole-{konsoles[0]}"
        session_group = self._process_group_of(process_id)
        tabs = [
            TerminalTab(service, path)
            for path in self._tab_paths(service)
            if self._process_in_front(service, path) == session_group
        ]
        if len(tabs) != 1:
            count = "no tab" if not tabs else f"{len(tabs)} tabs"
            raise TypingRefused(f"I found {count} of Konsole for the session, so I typed nothing.")
        return tabs[0]

    def input_line(self, tab: TerminalTab) -> str | None:
        screen_text = self._qdbus(tab.terminal, tab.tab, "getAllDisplayedText")
        return input_line_of(screen_text)

    def send_line(self, tab: TerminalTab, text: str) -> None:
        self._qdbus(tab.terminal, tab.tab, "sendText", text)
        self._pause(_SECONDS_BEFORE_ENTER)
        self._qdbus(tab.terminal, tab.tab, "sendText", "\r")

    def _tab_paths(self, service: str) -> list[str]:
        paths = self._qdbus(service).split()
        return [path for path in paths if _TAB_PATH.fullmatch(path)]

    def _process_in_front(self, service: str, path: str) -> int | None:
        """The process group that the keyboard of the tab reaches.

        While the session is paused, a shell is in front, with a group of its own, so the text
        cannot reach a shell.
        """
        return _number(self._qdbus(service, path, "foregroundProcessId"))

    def _process_group_of(self, process_id: int) -> int:
        group = _number(self._program(["ps", "-o", "pgid=", "-p", str(process_id)]))
        if group is None:
            raise TypingRefused("I cannot read the process of the session, so I typed nothing.")
        return group

    def _process_chain(self, process_id: int) -> list[tuple[int, str]]:
        """The process and its parents, each with its name, up to the first process."""
        chain = []
        current: int | None = process_id
        while current is not None and current > 1 and len(chain) < _MOST_PARENTS:
            parent, name = self._parent_and_name(current)
            chain.append((current, name))
            current = parent
        return chain

    def _parent_and_name(self, process_id: int) -> tuple[int | None, str]:
        output = self._program(["ps", "-o", "ppid=", "-o", "comm=", "-p", str(process_id)])
        parent, _, name = output.strip().partition(" ")
        if not parent:
            return None, ""
        return _number(parent), name.strip()

    def _qdbus(self, *arguments: str) -> str:
        return self._program([_QDBUS, *arguments])

    def _program(self, command: list[str]) -> str:
        program = command[0]
        try:
            finished = self._run(
                command, capture_output=True, text=True, timeout=_SECONDS_FOR_ONE_CALL, check=False
            )
        except FileNotFoundError as error:
            raise TypingRefused(f"The program {program} is missing.") from error
        except (OSError, subprocess.SubprocessError) as error:
            raise TypingRefused(f"{program} failed: {error}") from error
        if finished.returncode != 0:
            reason = finished.stderr.strip().splitlines()[-1:] or ["it gave no reason"]
            raise TypingRefused(f"{program} failed, so I typed nothing: {reason[0]}")
        return finished.stdout


def input_line_of(screen_text: str) -> str | None:
    """The text after the prompt in the last input line on the screen, or None without one.

    The grey hint `Try "..."` that an empty input line shows counts as no text.
    """
    for line in reversed(screen_text.splitlines()):
        content = line.strip().strip(_FRAME_CHARACTERS)
        for mark in _PROMPT_MARKS:
            if content.startswith(mark):
                text = content.removeprefix(mark).strip()
                return "" if _PLACEHOLDER.fullmatch(text) else text
    return None


def _number(text: str) -> int | None:
    try:
        return int(text.strip())
    except ValueError:
        return None

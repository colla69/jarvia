import subprocess

import pytest

from jarvia.terminal_konsole import KonsoleTerminals, input_line_of
from jarvia.terminal_typing import TerminalTab, TypingRefused

# A made-up process tree: claude 4242 runs in bash 4200, in Konsole 100, under systemd 1.
PROCESSES = {4242: (4200, "claude"), 4200: (100, "bash"), 100: (1, "konsole")}
SERVICE = "org.kde.konsole-100"


class FakeSystem:
    """Stands in for `subprocess.run` with `ps` and `qdbus6`, and records each command line."""

    def __init__(self, processes=PROCESSES, tabs=None):
        self._processes = processes
        # Each tab: its path and the process group in front. Each process leads its own group.
        self._tabs = tabs if tabs is not None else {"/Sessions/1": 300}
        self.command_lines = []

    def __call__(self, command_line, **options):
        self.command_lines.append(command_line)
        if command_line[:3] == ["ps", "-o", "pgid="]:
            return self._finished(f"{command_line[-1]}\n")
        if command_line[0] == "ps":
            parent, name = self._processes.get(int(command_line[-1]), ("", ""))
            return self._finished(f"{parent} {name}\n")
        arguments = command_line[1:]
        if arguments == [SERVICE]:
            return self._finished("/\n/MainApplication\n/Windows/1\n" + "\n".join(self._tabs))
        path, method = arguments[1], arguments[2]
        answer = self._tabs[path] if method == "foregroundProcessId" else ""
        return self._finished(f"{answer}\n")

    @staticmethod
    def _finished(stdout):
        return subprocess.CompletedProcess([], 0, stdout, "")


def _konsole(system):
    return KonsoleTerminals(run=system, pause=lambda seconds: None)


def test_the_tab_with_the_session_in_front_is_found_through_the_process_tree():
    system = FakeSystem(tabs={"/Sessions/1": 300, "/Sessions/2": 4242})

    assert _konsole(system).tab_of(4242) == TerminalTab(SERVICE, "/Sessions/2")


def test_a_session_that_konsole_started_itself_has_its_tab():
    processes = {4242: (100, "claude"), 100: (1, "konsole")}
    system = FakeSystem(processes=processes, tabs={"/Sessions/1": 4242})

    assert _konsole(system).tab_of(4242) == TerminalTab(SERVICE, "/Sessions/1")


def test_a_session_that_is_paused_in_its_shell_has_no_tab():
    system = FakeSystem(tabs={"/Sessions/2": 4200})

    with pytest.raises(TypingRefused, match="no tab"):
        _konsole(system).tab_of(4242)


def test_a_session_that_is_paused_under_an_inner_shell_has_no_tab():
    processes = {
        4242: (4210, "claude"),
        4210: (4200, "bash"),
        4200: (100, "bash"),
        100: (1, "konsole"),
    }
    system = FakeSystem(processes=processes, tabs={"/Sessions/2": 4210})

    with pytest.raises(TypingRefused, match="no tab"):
        _konsole(system).tab_of(4242)


def test_two_tabs_that_fit_are_refused():
    system = FakeSystem(tabs={"/Sessions/1": 4242, "/Sessions/2": 4242})

    with pytest.raises(TypingRefused, match="2 tabs"):
        _konsole(system).tab_of(4242)


def test_a_session_outside_konsole_is_refused():
    processes = {4242: (4200, "claude"), 4200: (90, "bash"), 90: (1, "kitty")}

    with pytest.raises(TypingRefused, match="does not run in Konsole"):
        _konsole(FakeSystem(processes=processes)).tab_of(4242)


def test_the_line_goes_into_the_tab_and_enter_comes_after_it():
    system = FakeSystem()
    tab = TerminalTab(SERVICE, "/Sessions/2")

    _konsole(system).send_line(tab, "/model sonnet")

    assert system.command_lines == [
        ["qdbus6", SERVICE, "/Sessions/2", "sendText", "/model sonnet"],
        ["qdbus6", SERVICE, "/Sessions/2", "sendText", "\r"],
    ]


def test_a_missing_qdbus_refuses():
    def run(command_line, **options):
        raise FileNotFoundError(command_line[0])

    with pytest.raises(TypingRefused, match="qdbus6 is missing"):
        KonsoleTerminals(run=run).input_line(TerminalTab(SERVICE, "/Sessions/2"))


@pytest.mark.parametrize(
    ("screen_text", "expected"),
    [
        ("● Done.\n\n╭──────╮\n│ >            │\n╰──────╯\n  ? for shortcuts", ""),
        ("> earlier question\n● Done.\n────\n> \n────\n", ""),
        ('────\n> Try "write a test for app.py"\n────', ""),
        ("────\n❯ fix the bug\n────", "fix the bug"),
        ("Do you want to proceed?\n❯ 1. Yes\n  2. No", "1. Yes"),
        ("$ ls\nnotes.txt", None),
    ],
)
def test_the_input_line_is_read_from_the_bottom_of_the_screen(screen_text, expected):
    assert input_line_of(screen_text) == expected

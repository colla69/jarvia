import pytest

from jarvia.claude_brain import BrainChoice
from jarvia.local_sessions import RunningSession
from jarvia.screen_control import ScreenError
from jarvia.terminal_typing import SessionTyping, TerminalTab, TypingRefused

ALPHA_TAB = TerminalTab("org.kde.konsole-100", "/Sessions/2")
IDLE_ALPHA = RunningSession("alpha", "/work/alpha", 4242, None, status="idle")


class FakeTerminals:
    """Stands in for the terminals of the desktop, and records each line it types."""

    def __init__(self, tabs=None, input_lines=None):
        self._tabs = tabs if tabs is not None else [ALPHA_TAB]
        self._input_lines = list(input_lines) if input_lines is not None else None
        self.looked_up = []
        self.sent = []

    def tab_of(self, process_id):
        self.looked_up.append(process_id)
        tab = self._tabs[min(len(self.looked_up), len(self._tabs)) - 1]
        if isinstance(tab, Exception):
            raise tab
        return tab

    def input_line(self, tab):
        if self._input_lines is None:
            return ""
        return self._input_lines.pop(0) if len(self._input_lines) > 1 else self._input_lines[0]

    def send_line(self, tab, text):
        self.sent.append((tab, text))


class FakeSessionList:
    """Gives one list of sessions for each read, and the last one again after that."""

    def __init__(self, *lists):
        self._lists = list(lists)
        self.reads = 0

    def __call__(self):
        self.reads += 1
        return self._lists[min(self.reads, len(self._lists)) - 1]


def _typing(sessions, terminals, refuse_when_stopped=lambda: None):
    return SessionTyping(sessions, terminals, refuse_when_stopped, pause=lambda seconds: None)


def test_the_tab_of_the_session_gets_exactly_the_command():
    terminals = FakeTerminals()

    line = _typing(FakeSessionList([IDLE_ALPHA]), terminals).change("Alpha", BrainChoice("sonnet"))

    assert terminals.looked_up == [4242, 4242]
    assert terminals.sent == [(ALPHA_TAB, "/model sonnet")]
    assert "/model sonnet" in line


def test_a_model_and_an_effort_are_two_commands():
    terminals = FakeTerminals()

    _typing(FakeSessionList([IDLE_ALPHA]), terminals).change("alpha", BrainChoice("opus", "max"))

    assert [text for _, text in terminals.sent] == ["/model opus", "/effort max"]


@pytest.mark.parametrize(
    ("session", "reason"),
    [
        (RunningSession("alpha", "/work/alpha", 4242, None, status="busy"), "works"),
        (RunningSession("alpha", "/work/alpha", 4242, None, status="waiting"), "asks"),
        (RunningSession("alpha", "/work/alpha", None, "bg-1", status="idle"), "no terminal"),
    ],
)
def test_nothing_is_typed_into_a_session_that_is_not_ready(session, reason):
    terminals = FakeTerminals()

    with pytest.raises(TypingRefused, match=reason):
        _typing(FakeSessionList([session]), terminals).change("alpha", BrainChoice("sonnet"))

    assert terminals.sent == []


@pytest.mark.parametrize(
    ("input_line", "reason"), [("fix the bug", "holds text"), (None, "no empty input line")]
)
def test_nothing_is_typed_without_an_empty_input_line(input_line, reason):
    terminals = FakeTerminals(input_lines=[input_line])

    with pytest.raises(TypingRefused, match=reason):
        _typing(FakeSessionList([IDLE_ALPHA]), terminals).change("alpha", BrainChoice("sonnet"))

    assert terminals.sent == []


def test_nothing_is_typed_when_two_tabs_fit():
    terminals = FakeTerminals(tabs=[TypingRefused("I found 2 tabs of Konsole for the session.")])

    with pytest.raises(TypingRefused, match="2 tabs"):
        _typing(FakeSessionList([IDLE_ALPHA]), terminals).change("alpha", BrainChoice("sonnet"))

    assert terminals.sent == []


def test_nothing_is_typed_when_two_sessions_have_the_name():
    sessions = FakeSessionList([IDLE_ALPHA, IDLE_ALPHA])
    terminals = FakeTerminals()

    with pytest.raises(TypingRefused, match="Several"):
        _typing(sessions, terminals).change("alpha", BrainChoice("sonnet"))

    assert terminals.sent == []


def test_a_session_that_starts_working_before_the_first_key_gets_nothing():
    busy_alpha = RunningSession("alpha", "/work/alpha", 4242, None, status="busy")
    terminals = FakeTerminals()

    with pytest.raises(TypingRefused, match="works"):
        _typing(FakeSessionList([IDLE_ALPHA], [busy_alpha]), terminals).change(
            "alpha", BrainChoice("sonnet")
        )

    assert terminals.sent == []


def test_text_typed_by_the_owner_before_the_first_key_stops_the_typing():
    terminals = FakeTerminals(input_lines=["", "h"])

    with pytest.raises(TypingRefused, match="holds text"):
        _typing(FakeSessionList([IDLE_ALPHA]), terminals).change("alpha", BrainChoice("sonnet"))

    assert terminals.sent == []


def test_another_tab_before_the_first_key_stops_the_typing():
    other_tab = TerminalTab("org.kde.konsole-100", "/Sessions/3")
    terminals = FakeTerminals(tabs=[ALPHA_TAB, other_tab])

    with pytest.raises(TypingRefused, match="changed"):
        _typing(FakeSessionList([IDLE_ALPHA]), terminals).change("alpha", BrainChoice("sonnet"))

    assert terminals.sent == []


def test_the_stop_of_the_screen_work_stops_the_typing():
    def refuse_when_stopped():
        raise ScreenError("The owner stopped the screen work.")

    terminals = FakeTerminals()

    with pytest.raises(ScreenError):
        _typing(FakeSessionList([IDLE_ALPHA]), terminals, refuse_when_stopped).change(
            "alpha", BrainChoice("sonnet")
        )

    assert terminals.sent == []


def test_a_refusal_after_the_model_names_what_was_typed():
    terminals = FakeTerminals(input_lines=["", "", "/model opus"])

    line = _typing(FakeSessionList([IDLE_ALPHA]), terminals).change(
        "alpha", BrainChoice("opus", "high")
    )

    assert [text for _, text in terminals.sent] == ["/model opus"]
    assert line.startswith("I typed /model opus into alpha, but not /effort high")


@pytest.mark.parametrize(
    "choice", [BrainChoice("--danger"), BrainChoice("sonnet", "hardest"), BrainChoice()]
)
def test_a_refused_value_is_refused_before_anything_is_looked_up(choice):
    sessions = FakeSessionList([IDLE_ALPHA])
    terminals = FakeTerminals()

    with pytest.raises(TypingRefused):
        _typing(sessions, terminals).change("alpha", choice)

    assert sessions.reads == 0
    assert terminals.looked_up == []


def test_a_session_in_one_tab_runs_in_a_terminal_also_while_it_works():
    busy_alpha = RunningSession("alpha", "/work/alpha", 4242, None, status="busy")
    terminals = FakeTerminals(input_lines=["hello"])

    assert _typing(FakeSessionList([busy_alpha]), terminals).runs_in_terminal("Alpha")
    assert terminals.looked_up == [4242]
    assert terminals.sent == []


def test_a_session_outside_one_tab_runs_in_no_terminal():
    terminals = FakeTerminals(tabs=[TypingRefused("The session runs outside Konsole.")])

    assert not _typing(FakeSessionList([IDLE_ALPHA]), terminals).runs_in_terminal("alpha")


@pytest.mark.parametrize(
    "sessions",
    [
        None,
        [],
        [RunningSession("alpha", "/work/alpha", None, "bg-1", status="idle")],
        [IDLE_ALPHA, RunningSession("alpha", "/work/other", 4343, None, status="idle")],
    ],
)
def test_a_session_without_one_process_is_looked_up_in_no_terminal(sessions):
    terminals = FakeTerminals()

    assert not _typing(FakeSessionList(sessions), terminals).runs_in_terminal("alpha")
    assert terminals.looked_up == []

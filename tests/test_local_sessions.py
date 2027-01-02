import json
import subprocess
from pathlib import Path

import pytest

from jarvia.local_sessions import (
    LocalSessionWatch,
    RunningSession,
    read_local_sessions,
    read_running_sessions,
)
from jarvia.session_board import CardState, LocalActivity, LocalSession, cards, set_card

# A made-up output of `claude agents --json`, with one interactive and one background entry.
AGENTS_OUTPUT = (Path(__file__).parent / "fixtures" / "claude_agents.json").read_text()
ALPHA_SESSION_ID = "11111111-1111-4111-8111-111111111111"
BETA_SESSION_ID = "22222222-2222-4222-8222-222222222222"


class FakeRun:
    """Stands in for `subprocess.run`, and records each command line."""

    def __init__(self, stdout="", returncode=0, error=None):
        self._stdout = stdout
        self._returncode = returncode
        self._error = error
        self.command_lines = []

    def __call__(self, command_line, **options):
        self.command_lines.append(command_line)
        self.options = options
        if self._error is not None:
            raise self._error
        return subprocess.CompletedProcess(command_line, self._returncode, self._stdout, "")


def _output_with(entries):
    return json.dumps([*json.loads(AGENTS_OUTPUT), *entries])


def _session_of(entry):
    entry = {"name": "gamma", "cwd": "/work/gamma", **entry}
    [session] = read_local_sessions("claude", run=FakeRun(json.dumps([entry])))
    return session


def _activity_of(entry):
    return _session_of(entry).activity


def _is_shown(entry):
    return _session_of(entry).is_shown


def _quiet(name):
    return LocalSession(name, f"/work/{name}", LocalActivity.QUIET)


def test_read_local_sessions_reads_interactive_and_background_entries():
    run = FakeRun(AGENTS_OUTPUT)

    sessions = read_local_sessions("my-claude", run=run)

    assert sessions == [
        LocalSession("alpha", "/work/alpha", LocalActivity.BUSY),
        LocalSession("beta", "/work/beta", LocalActivity.QUIET, is_shown=False),
    ]
    assert run.command_lines == [["my-claude", "agents", "--json"]]
    assert run.options["timeout"] == 5
    assert "shell" not in run.options


def test_read_local_sessions_skips_an_entry_without_a_name():
    output = _output_with([{"cwd": "/work/gamma", "kind": "interactive"}, {"name": ""}])

    sessions = read_local_sessions("claude", run=FakeRun(output))

    assert [session.name for session in sessions] == ["alpha", "beta"]


def test_a_busy_interactive_session_is_busy():
    assert _activity_of({"kind": "interactive", "status": "busy"}) is LocalActivity.BUSY


def test_a_working_background_session_is_shown_and_busy():
    entry = {"kind": "background", "state": "working"}

    assert _is_shown(entry)
    assert _activity_of(entry) is LocalActivity.BUSY


def test_a_blocked_background_session_is_not_shown():
    assert not _is_shown({"kind": "background", "state": "blocked"})


def test_a_done_background_session_is_not_shown():
    assert not _is_shown({"kind": "background", "state": "done"})


@pytest.mark.parametrize(
    "entry",
    [
        {"kind": "interactive", "status": "busy"},
        {"kind": "interactive", "status": "idle"},
        {"kind": "interactive", "status": "blocked"},
        {"kind": "interactive"},
        {"status": "idle"},
    ],
)
def test_an_interactive_session_is_shown_in_every_status(entry):
    assert _is_shown(entry)


@pytest.mark.parametrize(
    "entry",
    [{"kind": "interactive", "status": "idle"}, {"kind": "background", "state": "done"}],
)
def test_an_idle_or_done_session_is_quiet(entry):
    assert _activity_of(entry) is LocalActivity.QUIET


def test_an_entry_without_status_and_state_is_quiet():
    assert _activity_of({"kind": "interactive"}) is LocalActivity.QUIET


@pytest.mark.parametrize(
    "run",
    [
        FakeRun(error=subprocess.TimeoutExpired(["claude"], 5)),
        FakeRun("this is no JSON"),
        FakeRun('{"name": "alpha"}'),
        FakeRun(AGENTS_OUTPUT, returncode=1),
        FakeRun(error=FileNotFoundError("claude")),
    ],
)
def test_read_local_sessions_returns_none_on_a_timeout_and_on_bad_json(run):
    assert read_local_sessions("claude", run=run) is None


def test_the_failure_is_logged_once_until_a_read_works(caplog):
    failing = FakeRun("this is no JSON")
    # An earlier test may have left a failure behind.
    read_local_sessions("claude", run=FakeRun(AGENTS_OUTPUT))

    read_local_sessions("claude", run=failing)
    read_local_sessions("claude", run=failing)
    read_local_sessions("claude", run=FakeRun(AGENTS_OUTPUT))
    read_local_sessions("claude", run=failing)

    logged = [record for record in caplog.records if "local_sessions_not_read" in record.message]
    assert len(logged) == 2


def test_the_watch_puts_the_sessions_on_the_board(tmp_path):
    watch = LocalSessionWatch(lambda: [_quiet("alpha")], tmp_path, 60, own_folders=())

    watch.look_once()

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_the_watch_passes_sessions_of_own_folders_as_own_names(tmp_path):
    own_folder = tmp_path / "helper"
    own_folder.mkdir()
    board = tmp_path / "board"
    set_card(board, "router", CardState.IDLE)
    sessions = [
        _quiet("alpha"),
        LocalSession("router", str(own_folder), LocalActivity.BUSY),
    ]
    watch = LocalSessionWatch(lambda: sessions, board, 60, own_folders=[own_folder])

    watch.look_once()

    assert [card.session_name for card in cards(board)] == ["alpha"]
    assert (board / "own-sessions.list").read_text() == "router\n"


def test_the_watch_gives_no_card_to_a_session_that_is_not_shown(tmp_path):
    old_background = LocalSession("beta", "/work/beta", LocalActivity.QUIET, is_shown=False)
    watch = LocalSessionWatch(
        lambda: [_quiet("alpha"), old_background], tmp_path, 60, own_folders=()
    )

    watch.look_once()

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_the_watch_removes_the_card_of_a_background_session_that_stops_working(tmp_path):
    working = LocalSession("beta", "/work/beta", LocalActivity.BUSY)
    stopped = LocalSession("beta", "/work/beta", LocalActivity.QUIET, is_shown=False)
    seen = [[working]]
    watch = LocalSessionWatch(lambda: seen[-1], tmp_path, 60, own_folders=())
    watch.look_once()
    assert [(card.session_name, card.state) for card in cards(tmp_path)] == [
        ("beta", CardState.WORKING)
    ]

    seen.append([stopped])
    watch.look_once()

    assert cards(tmp_path) == []


def test_the_watch_changes_nothing_when_the_list_is_unknown(tmp_path):
    LocalSessionWatch(lambda: [_quiet("alpha")], tmp_path, 60, own_folders=()).look_once()
    set_card(tmp_path, "alpha", CardState.WORKING)
    watch = LocalSessionWatch(lambda: None, tmp_path, 60, own_folders=())

    watch.look_once()

    assert [(card.session_name, card.state) for card in cards(tmp_path)] == [
        ("alpha", CardState.WORKING)
    ]


def test_the_watch_thread_looks_at_once_and_stops(tmp_path):
    looked = []

    def read_sessions():
        looked.append(True)
        return [_quiet("alpha")]

    watch = LocalSessionWatch(read_sessions, tmp_path, 60, own_folders=())
    watch.start()
    watch.stop()

    assert looked == [True]
    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_read_running_sessions_gives_the_pid_of_an_interactive_session():
    sessions = read_running_sessions("claude", run=FakeRun(AGENTS_OUTPUT))

    assert sessions[0] == RunningSession(
        "alpha", "/work/alpha", 4242, None, ALPHA_SESSION_ID, "busy"
    )


def test_a_running_session_is_idle_only_with_the_status_idle():
    output = _output_with([{"name": "gamma", "pid": 7, "status": "idle"}])

    sessions = read_running_sessions("claude", run=FakeRun(output))

    assert [session.is_idle for session in sessions] == [False, False, True]


def test_read_running_sessions_gives_the_id_of_a_background_session():
    # An `id` on an entry that is not a background one is no background id.
    output = _output_with([{"name": "gamma", "cwd": "/work/gamma", "id": "bg-2"}])

    sessions = read_running_sessions("claude", run=FakeRun(output))

    assert sessions[1:] == [
        RunningSession("beta", "/work/beta", None, "bg-1", BETA_SESSION_ID),
        RunningSession("gamma", "/work/gamma", None, None),
    ]


def test_read_running_sessions_gives_the_session_id():
    # An empty id or one that is no text is no id.
    output = _output_with(
        [
            {"name": "gamma", "cwd": "/work/gamma", "sessionId": ""},
            {"name": "delta", "cwd": "/work/delta", "sessionId": 7},
        ]
    )

    sessions = read_running_sessions("claude", run=FakeRun(output))

    assert [session.session_id for session in sessions] == [
        ALPHA_SESSION_ID,
        BETA_SESSION_ID,
        None,
        None,
    ]


def test_read_running_sessions_gives_none_when_the_list_cannot_be_read():
    assert read_running_sessions("claude", run=FakeRun(returncode=1)) is None
    assert read_running_sessions("claude", run=FakeRun("no json")) is None

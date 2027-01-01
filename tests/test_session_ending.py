import signal
import subprocess
from pathlib import Path

from jarvia.local_sessions import RunningSession
from jarvia.session_ending import EndResult, end_session

HELPER_FOLDER = Path("/home/owner/jarvia")


class FakeRun:
    """Stands in for `subprocess.run`, and records each command line."""

    def __init__(self, returncode=0, error=None):
        self._returncode = returncode
        self._error = error
        self.command_lines = []

    def __call__(self, command_line, **options):
        self.command_lines.append(command_line)
        self.options = options
        if self._error is not None:
            raise self._error
        return subprocess.CompletedProcess(command_line, self._returncode, "", "")


class FakeKill:
    """Stands in for `os.kill`, and records each process and signal."""

    def __init__(self, error=None):
        self._error = error
        self.signals = []

    def __call__(self, process_id, signal_number):
        self.signals.append((process_id, signal_number))
        if self._error is not None:
            raise self._error


def _end(name, sessions, run=None, end_process=None):
    run = run or FakeRun()
    end_process = end_process or FakeKill()
    result = end_session(
        name,
        "my-claude",
        own_folders=[HELPER_FOLDER],
        read_sessions=lambda command: sessions,
        run=run,
        end_process=end_process,
    )
    return result, run, end_process


def test_an_interactive_session_gets_sigterm():
    sessions = [RunningSession("alpha", "/work/alpha", 4242, None)]

    result, run, kill = _end("Alpha", sessions)

    assert result == EndResult.STOPPED
    assert kill.signals == [(4242, signal.SIGTERM)]
    assert run.command_lines == []


def test_a_background_session_is_stopped_with_claude_stop_and_its_id():
    sessions = [RunningSession("beta", "/work/beta", None, "bg-1")]

    result, run, kill = _end("beta", sessions)

    assert result == EndResult.STOPPED
    assert run.command_lines == [["my-claude", "stop", "bg-1"]]
    assert run.options["timeout"] == 15
    assert "shell" not in run.options
    assert kill.signals == []


def test_a_session_with_another_name_is_not_touched():
    sessions = [
        RunningSession("alpha", "/work/alpha", 4242, None),
        RunningSession("beta", "/work/beta", 4343, None),
        RunningSession("gamma", "/work/gamma", None, "bg-3"),
    ]

    result, run, kill = _end("beta", sessions)

    assert result == EndResult.STOPPED
    assert kill.signals == [(4343, signal.SIGTERM)]
    assert run.command_lines == []


def test_a_session_in_one_of_jarvias_own_folders_is_never_stopped():
    sessions = [RunningSession("helper", str(HELPER_FOLDER), 4242, None)]

    result, run, kill = _end("helper", sessions)

    assert result == EndResult.NOT_ON_THIS_MACHINE
    assert kill.signals == []
    assert run.command_lines == []


def test_a_process_that_is_already_gone_counts_as_stopped():
    sessions = [RunningSession("alpha", "/work/alpha", 4242, None)]

    result, _, _ = _end("alpha", sessions, end_process=FakeKill(ProcessLookupError()))

    assert result == EndResult.STOPPED


def test_a_process_of_another_user_gives_could_not_stop():
    sessions = [RunningSession("alpha", "/work/alpha", 4242, None)]

    result, _, _ = _end("alpha", sessions, end_process=FakeKill(PermissionError()))

    assert result == EndResult.COULD_NOT_STOP


def test_a_name_that_is_not_listed_gives_not_on_this_machine():
    sessions = [RunningSession("alpha", "/work/alpha", 4242, None)]

    result, _, kill = _end("delta", sessions)

    assert result == EndResult.NOT_ON_THIS_MACHINE
    assert kill.signals == []


def test_a_list_that_cannot_be_read_gives_could_not_stop():
    result, _, kill = _end("alpha", None)

    assert result == EndResult.COULD_NOT_STOP
    assert kill.signals == []


def test_a_failing_claude_stop_gives_could_not_stop():
    sessions = [RunningSession("beta", "/work/beta", None, "bg-1")]

    failing, _, _ = _end("beta", sessions, run=FakeRun(returncode=1))
    too_slow, _, _ = _end(
        "beta", sessions, run=FakeRun(error=subprocess.TimeoutExpired("claude", 15))
    )

    assert failing == EndResult.COULD_NOT_STOP
    assert too_slow == EndResult.COULD_NOT_STOP

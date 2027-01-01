import json
import subprocess
from pathlib import Path

import pytest

from jarvia.local_sessions import LocalSessionWatch, local_session_names
from jarvia.session_board import CardState, cards, set_card

# A made-up output of `claude agents --json`, with one interactive and one background entry.
AGENTS_OUTPUT = (Path(__file__).parent / "fixtures" / "claude_agents.json").read_text()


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


def test_local_session_names_reads_interactive_and_background_entries():
    run = FakeRun(AGENTS_OUTPUT)

    names = local_session_names("my-claude", run=run)

    assert names == ["alpha", "beta"]
    assert run.command_lines == [["my-claude", "agents", "--json"]]
    assert run.options["timeout"] == 5
    assert "shell" not in run.options


def test_local_session_names_skips_an_entry_without_a_name():
    output = _output_with([{"cwd": "/work/gamma", "kind": "interactive"}, {"name": ""}])

    assert local_session_names("claude", run=FakeRun(output)) == ["alpha", "beta"]


def test_local_session_names_skips_an_excluded_folder():
    names = local_session_names(
        "claude", run=FakeRun(AGENTS_OUTPUT), excluded_folders=[Path("/work/beta")]
    )

    assert names == ["alpha"]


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
def test_local_session_names_returns_none_on_a_timeout_and_on_bad_json(run):
    assert local_session_names("claude", run=run) is None


def test_the_failure_is_logged_once_until_a_read_works(caplog):
    failing = FakeRun("this is no JSON")
    # An earlier test may have left a failure behind.
    local_session_names("claude", run=FakeRun(AGENTS_OUTPUT))

    local_session_names("claude", run=failing)
    local_session_names("claude", run=failing)
    local_session_names("claude", run=FakeRun(AGENTS_OUTPUT))
    local_session_names("claude", run=failing)

    logged = [record for record in caplog.records if "local_sessions_not_read" in record.message]
    assert len(logged) == 2


def test_the_watch_puts_the_sessions_on_the_board(tmp_path):
    watch = LocalSessionWatch(lambda: ["alpha"], tmp_path, every_seconds=60)

    watch.look_once()

    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]


def test_the_watch_changes_nothing_when_the_list_is_unknown(tmp_path):
    LocalSessionWatch(lambda: ["alpha"], tmp_path, every_seconds=60).look_once()
    set_card(tmp_path, "alpha", CardState.WORKING)
    watch = LocalSessionWatch(lambda: None, tmp_path, every_seconds=60)

    watch.look_once()

    assert [(card.session_name, card.state) for card in cards(tmp_path)] == [
        ("alpha", CardState.WORKING)
    ]


def test_the_watch_thread_looks_at_once_and_stops(tmp_path):
    looked = []

    def read_names():
        looked.append(True)
        return ["alpha"]

    watch = LocalSessionWatch(read_names, tmp_path, every_seconds=60)
    watch.start()
    watch.stop()

    assert looked == [True]
    assert [card.session_name for card in cards(tmp_path)] == ["alpha"]

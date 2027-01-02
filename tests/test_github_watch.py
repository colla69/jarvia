import json
import logging
import threading

import pytest

from fakes import FakeClock
from jarvia.github_watch import GhError, GitHubWatch, run_gh
from jarvia.notices import LONGEST_NOTICE

EVERY_SECONDS = 60
CANNOT_REACH = "I cannot reach GitHub."
ENGINE_ISSUE_1 = "[issue 1](https://github.com/ada/engine/issues/1)"
ENGINE_PULL_REQUEST_2 = "[pull request 2](https://github.com/ada/engine/pull/2)"
LOOM_PULL_REQUEST_2 = "[pull request 2](https://github.com/ada/loom/pull/2)"


class FakeGitHub:
    """Answers `gh issue list` and `gh pr list` from `issues` and `pull_requests`."""

    def __init__(self) -> None:
        self.issues: dict[str, dict[int, tuple[str, list[str]]]] = {}
        self.pull_requests: dict[str, dict[int, tuple[str, list[str]]]] = {}
        self.problem: Exception | None = None
        self.calls: list[list[str]] = []

    def run_gh(self, arguments: list[str]) -> str:
        self.calls.append(arguments)
        if self.problem is not None:
            raise self.problem
        repository = arguments[arguments.index("--repo") + 1]
        items = {"issue": self.issues, "pr": self.pull_requests}[arguments[0]]
        url_part = {"issue": "issues", "pr": "pull"}[arguments[0]]
        return json.dumps(
            [
                {
                    "number": number,
                    "title": title,
                    "labels": [{"name": name} for name in labels],
                    "url": f"https://github.com/{repository}/{url_part}/{number}",
                }
                for number, (title, labels) in items.get(repository, {}).items()
            ]
        )


@pytest.fixture
def github():
    return FakeGitHub()


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def state_folder(tmp_path):
    return tmp_path / ".jarvia"


@pytest.fixture
def start_watch(github, clock, state_folder):
    """Start a new instance of the watch, as Jarvia does at a start, and return its `next_round`."""

    def start(repositories=("ada/engine", "ada/loom"), labels=("on-dev", "needs-input")):
        watch = GitHubWatch(
            repositories,
            labels,
            EVERY_SECONDS,
            state_folder,
            run_gh=github.run_gh,
            clock=clock,
        )

        def run():
            watch.look_if_due()
            clock.now += EVERY_SECONDS
            notices = []
            while (notice := watch.next_notice(0)) is not None:
                notices.append(notice)
            return notices

        return run

    return start


@pytest.fixture
def next_round(start_watch):
    """Run the next round of a watch on two repositories and return its notices."""
    return start_watch()


def test_the_first_round_says_nothing(github, next_round):
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}

    assert next_round() == []
    assert next_round() == []


def test_a_new_label_gives_one_notice(github, next_round):
    github.issues["ada/engine"] = {1: ("Add gears", ["bug"])}
    next_round()

    github.issues["ada/engine"] = {1: ("Add gears", ["bug", "on-dev"])}

    assert next_round() == [f"engine: {ENGINE_ISSUE_1}, Add gears, is now on-dev."]
    assert next_round() == []


def test_a_notice_links_to_the_issue(github, next_round):
    next_round()

    github.issues["ada/engine"] = {42: ("Add gears", ["on-dev"])}

    assert next_round() == [
        "engine: [issue 42](https://github.com/ada/engine/issues/42), Add gears, is now on-dev."
    ]


def test_a_pull_request_is_called_one(github, next_round):
    next_round()

    github.pull_requests["ada/loom"] = {2: ("Weave", ["on-dev"])}

    assert next_round() == [f"loom: {LOOM_PULL_REQUEST_2}, Weave, is now on-dev."]


def test_needs_input_asks_for_the_owner(github, next_round):
    next_round()

    github.issues["ada/engine"] = {1: ("Add gears", ["needs-input"])}
    github.pull_requests["ada/engine"] = {2: ("Weave", ["needs-input"])}

    assert next_round() == [
        f"engine: {ENGINE_ISSUE_1}, Add gears, needs you.",
        f"engine: {ENGINE_PULL_REQUEST_2}, Weave, needs you.",
    ]


def test_upper_and_lower_case_in_a_label_make_no_difference(github, next_round):
    next_round()

    github.issues["ada/engine"] = {1: ("Add gears", ["Needs-Input", "On-Dev"])}

    assert next_round() == [
        f"engine: {ENGINE_ISSUE_1}, Add gears, is now on-dev.",
        f"engine: {ENGINE_ISSUE_1}, Add gears, needs you.",
    ]


def test_settings_that_are_listed_twice_give_one_notice(github, clock, state_folder):
    watch = GitHubWatch(
        ["ada/engine", "ada/engine"],
        ["done", "Done"],
        60,
        state_folder,
        run_gh=github.run_gh,
        clock=clock,
    )
    watch.look_if_due()
    github.issues["ada/engine"] = {1: ("Add gears", ["done"])}
    clock.now = 60
    watch.look_if_due()

    assert watch.next_notice(0) == f"engine: {ENGINE_ISSUE_1}, Add gears, is now done."
    assert watch.next_notice(0) is None


def test_a_label_that_nobody_watches_gives_nothing(github, next_round):
    next_round()

    github.issues["ada/engine"] = {1: ("Add gears", ["bug"])}

    assert next_round() == []


def test_a_label_that_comes_back_gives_a_notice_again(github, next_round):
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}
    next_round()
    github.issues["ada/engine"] = {1: ("Add gears", [])}
    assert next_round() == []

    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}

    assert next_round() == [f"engine: {ENGINE_ISSUE_1}, Add gears, is now on-dev."]


def test_a_long_title_is_cut_and_put_on_one_line(github, next_round):
    next_round()

    github.issues["ada/engine"] = {1: ("a\nb" + "x" * 100, ["on-dev"])}

    assert next_round() == [f"engine: {ENGINE_ISSUE_1}, a b{'x' * 77}, is now on-dev."]


def test_it_asks_for_all_issues_and_the_open_pull_requests(github, next_round):
    next_round()

    issue_call, pull_request_call = github.calls[:2]
    assert issue_call[:4] == ["issue", "list", "--repo", "ada/engine"]
    assert issue_call[issue_call.index("--state") + 1] == "all"
    assert pull_request_call[:4] == ["pr", "list", "--repo", "ada/engine"]
    assert pull_request_call[pull_request_call.index("--state") + 1] == "open"
    for call in [issue_call, pull_request_call]:
        assert call[call.index("--json") + 1] == "number,title,labels,url"
        # Without a limit, `gh` leaves out all but the newest 30.
        assert "--limit" in call


def test_it_waits_between_two_rounds(github, clock, state_folder):
    watch = GitHubWatch(
        ["ada/engine"], ["on-dev"], 60, state_folder, run_gh=github.run_gh, clock=clock
    )

    calls_after_each_look = []
    for now in [0, 59, 60, 61]:
        clock.now = now
        watch.look_if_due()
        calls_after_each_look.append(len(github.calls))

    assert calls_after_each_look == [2, 2, 4, 4]


@pytest.mark.parametrize(
    "problem", [FileNotFoundError(2, "No such file", "gh"), GhError("made-up problem")]
)
def test_a_failing_gh_gives_one_notice_until_it_works_again(github, next_round, caplog, problem):
    next_round()
    github.problem = problem

    assert next_round() == [CANNOT_REACH]
    assert next_round() == []
    assert [record.levelno for record in caplog.records] == [logging.ERROR]

    github.problem = None
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}
    assert next_round() == [f"engine: {ENGINE_ISSUE_1}, Add gears, is now on-dev."]

    github.problem = problem
    assert next_round() == [CANNOT_REACH]


def test_after_a_failing_start_the_first_round_that_works_says_nothing(github, next_round):
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}
    github.problem = GhError("made-up problem")
    assert next_round() == [CANNOT_REACH]

    github.problem = None

    assert next_round() == []


@pytest.mark.parametrize("output", ["not JSON", '[{"number": 1}]'])
def test_an_answer_of_an_unknown_shape_counts_as_a_failure(output, state_folder):
    watch = GitHubWatch(
        ["ada/engine"], ["on-dev"], 60, state_folder, run_gh=lambda arguments: output
    )

    watch.look_if_due()

    assert watch.next_notice(0) == CANNOT_REACH


def test_the_thread_looks_again_and_again_until_it_is_stopped(github, state_folder):
    rounds = 0

    def run_gh_with_a_new_label_each_time(arguments):
        nonlocal rounds
        rounds += 1
        github.issues["ada/engine"] = {rounds: ("Add gears", ["on-dev"])}
        return github.run_gh(arguments)

    watch = GitHubWatch(
        ["ada/engine"], ["on-dev"], 0.001, state_folder, run_gh=run_gh_with_a_new_label_each_time
    )
    watch.start()

    assert "is now on-dev." in watch.next_notice(5)
    assert "is now on-dev." in watch.next_notice(5)

    watch.stop()
    assert "github-watch" not in [thread.name for thread in threading.enumerate()]


def test_a_label_that_came_during_a_restart_is_told_once_after_it(github, start_watch):
    github.issues["ada/engine"] = {1: ("Add gears", ["bug"])}
    start_watch()()

    github.issues["ada/engine"] = {1: ("Add gears", ["bug", "on-dev"])}
    next_round_after_the_restart = start_watch()

    assert next_round_after_the_restart() == [
        f"engine: {ENGINE_ISSUE_1}, Add gears, is now on-dev."
    ]
    assert next_round_after_the_restart() == []


def test_a_label_that_was_told_is_not_told_again_after_a_restart(github, start_watch):
    next_round = start_watch()
    next_round()
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}
    assert len(next_round()) == 1

    assert start_watch()() == []


def test_a_notice_that_was_not_said_yet_is_said_after_a_restart(
    github, start_watch, clock, state_folder
):
    start_watch()()
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}
    watch_that_stops_before_it_speaks = GitHubWatch(
        ["ada/engine", "ada/loom"],
        ["on-dev", "needs-input"],
        EVERY_SECONDS,
        state_folder,
        run_gh=github.run_gh,
        clock=clock,
    )
    watch_that_stops_before_it_speaks.look_if_due()

    assert start_watch()() == [f"engine: {ENGINE_ISSUE_1}, Add gears, is now on-dev."]


@pytest.mark.parametrize("saved_text", [None, "not JSON", "[]", '{"ada/engine": {"x": 1}}'])
def test_without_saved_labels_that_work_the_first_round_only_records(
    github, start_watch, state_folder, saved_text
):
    state_folder.mkdir()
    if saved_text is not None:
        (state_folder / "github-watch.json").write_text(saved_text)
    github.issues["ada/engine"] = {1: ("Add gears", ["on-dev"])}

    assert start_watch()() == []


def test_a_repository_that_was_not_watched_before_is_only_recorded(github, start_watch):
    start_watch(repositories=["ada/engine"])()
    github.issues["ada/loom"] = {1: ("Weave", ["on-dev"])}

    assert start_watch(repositories=["ada/engine", "ada/loom"])() == []


def test_a_label_that_was_not_watched_before_is_only_recorded(github, start_watch):
    start_watch(labels=["on-dev"])()
    github.issues["ada/engine"] = {1: ("Add gears", ["needs-input"])}

    assert start_watch(labels=["on-dev", "needs-input"])() == []


def test_many_changes_during_a_restart_give_one_notice(github, start_watch):
    start_watch()()
    github.issues["ada/engine"] = {
        number: (f"Issue {number}", ["on-dev"]) for number in range(1, 8)
    }

    [notice] = start_watch()()

    assert notice == (
        "engine: 7 issues are now on-dev: issue 1, issue 2, issue 3, issue 4, issue 5, …."
    )


def test_one_notice_for_two_large_groups_stays_short_enough_to_keep_both(github, start_watch):
    start_watch()()
    github.issues["ada/engine"] = {
        number: (f"Issue {number}", ["on-dev"]) for number in range(1, 8)
    }
    github.pull_requests["ada/loom"] = {
        number: (f"Pull request {number}", ["needs-input"]) for number in range(1, 7)
    }

    [notice] = start_watch()()

    assert len(notice) <= LONGEST_NOTICE
    assert "engine: 7 issues are now on-dev: " in notice
    assert "loom: 6 pull requests need you: " in notice


def test_one_notice_for_many_changes_names_a_single_change_with_its_title(github, start_watch):
    start_watch()()
    github.issues["ada/engine"] = {
        number: (f"Issue {number}", ["on-dev"]) for number in range(1, 6)
    }
    github.pull_requests["ada/loom"] = {2: ("Weave", ["needs-input"])}

    [notice] = start_watch()()

    assert notice.startswith("engine: 5 issues are now on-dev: ")
    assert notice.endswith("; loom: pull request 2, Weave, needs you.")


def test_many_changes_in_a_later_round_give_one_notice_each(github, next_round):
    next_round()
    github.issues["ada/engine"] = {
        number: (f"Issue {number}", ["on-dev"]) for number in range(1, 8)
    }

    assert len(next_round()) == 7


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    """Write a shell script that `run_gh` finds in place of the real `gh`."""

    def write(script):
        command = tmp_path / "gh"
        command.write_text(f"#!/bin/sh\n{script}\n")
        command.chmod(0o755)

    monkeypatch.setenv("PATH", str(tmp_path))
    return write


def test_run_gh_returns_the_output(fake_gh):
    fake_gh('echo "$1 $2"')

    assert run_gh(["issue", "list"]) == "issue list\n"


def test_run_gh_reports_what_gh_said_when_it_failed(fake_gh):
    fake_gh('echo "made-up problem" >&2; exit 4')

    with pytest.raises(GhError, match="gh issue list --repo ada/engine failed: made-up problem"):
        run_gh(["issue", "list", "--repo", "ada/engine", "--state", "all"])

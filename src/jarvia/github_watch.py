"""Reports when an issue or a pull request on GitHub gets a label that the owner watches."""

import json
import logging
import os
import queue
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

from jarvia.notices import on_one_line

DEFAULT_LABELS = ("on-dev", "needs-input")
DEFAULT_EVERY_SECONDS = 60

NEEDS_INPUT_LABEL = "needs-input"
LONGEST_TITLE = 80
CANNOT_REACH_NOTICE = "I cannot reach GitHub."

# `gh` returns the newest first. An older issue than these is not watched.
_ITEMS_PER_LIST = 1000
_GH_TIMEOUT_SECONDS = 60
_STOP_TIMEOUT_SECONDS = 2

# How the notice names a thing, the `gh` command that lists it, and the states to ask for.
_LISTS = (("issue", "issue", "all"), ("pull request", "pr", "open"))

logger = logging.getLogger(__name__)


class GhError(Exception):
    """The `gh` command failed. The message holds what it reported."""


def run_gh(arguments: Sequence[str]) -> str:
    """Run the owner's `gh` command, which uses its own login, and return its output."""
    try:
        completed = subprocess.run(
            ["gh", *arguments],
            env={**os.environ, "GH_PROMPT_DISABLED": "1"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_GH_TIMEOUT_SECONDS,
            # Ctrl+C ends the chat. It must not reach `gh` and look like a failure.
            start_new_session=True,
        )
    except subprocess.TimeoutExpired as error:
        raise GhError(f"{_short_command(arguments)} took too long") from error
    if completed.returncode != 0:
        raise GhError(f"{_short_command(arguments)} failed: {completed.stderr.strip()}")
    return completed.stdout


@dataclass(frozen=True)
class _Item:
    """An issue or a pull request, as one round saw it."""

    repository: str
    kind: str
    number: int
    title: str
    labels: frozenset[str]
    url: str

    @property
    def identity(self) -> tuple[str, str, int]:
        return self.repository, self.kind, self.number

    def notice_for(self, label: str) -> str:
        repository_name = self.repository.split("/")[-1]
        title = on_one_line(self.title)[:LONGEST_TITLE]
        news = "needs you" if label == NEEDS_INPUT_LABEL else f"is now {label}"
        return f"{repository_name}: [{self.kind} {self.number}]({self.url}), {title}, {news}."


class GitHubWatch:
    """Asks GitHub for the labels every few seconds, in a thread of its own.

    The first round that works only records the labels. Each later round compares with the
    last round that worked. A round in which any call fails counts as failed as a whole.

    Example:
        watch = GitHubWatch(["owner/name"], ["on-dev"], every_seconds=60)
        watch.start()
        notice = watch.next_notice(timeout=0.2)
        watch.stop()
    """

    def __init__(
        self,
        repositories: Sequence[str],
        labels: Sequence[str],
        every_seconds: float,
        run_gh: Callable[[list[str]], str] = run_gh,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._repositories = tuple(dict.fromkeys(repositories))
        # GitHub ignores the case of a label, so all comparisons do too.
        self._labels = tuple(dict.fromkeys(label.casefold() for label in labels))
        self._every_seconds = every_seconds
        self._run_gh = run_gh
        self._clock = clock
        self._next_round_at = clock()
        self._last_labels: dict[tuple[str, str, int], frozenset[str]] | None = None
        self._is_failing = False
        self._notices: queue.Queue[str] = queue.Queue()
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="github-watch", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def next_notice(self, timeout: float) -> str | None:
        try:
            return self._notices.get(timeout=timeout)
        except queue.Empty:
            return None

    def look_if_due(self) -> None:
        """Run a round if the last one started `every_seconds` ago. The thread calls this."""
        now = self._clock()
        if now < self._next_round_at:
            return
        self._next_round_at = now + self._every_seconds
        try:
            items = list(self._ask_github())
        except Exception as error:
            self._report_failure(error)
            return
        self._is_failing = False
        self._report_new_labels(items)

    def _watch(self) -> None:
        while not self._must_stop.is_set():
            self.look_if_due()
            seconds_left = max(0, self._next_round_at - self._clock())
            self._must_stop.wait(min(seconds_left, threading.TIMEOUT_MAX))

    def _ask_github(self) -> Iterator[_Item]:
        for repository in self._repositories:
            for kind, gh_command, state in _LISTS:
                output = self._run_gh(_list_arguments(gh_command, repository, state))
                for entry in json.loads(output):
                    labels = frozenset(label["name"].casefold() for label in entry["labels"])
                    yield _Item(
                        repository, kind, entry["number"], entry["title"], labels, entry["url"]
                    )

    def _report_failure(self, error: Exception) -> None:
        if self._is_failing:
            return
        self._is_failing = True
        logger.error("github_watch_failed: %s: %s", type(error).__name__, error)
        self._notices.put(CANNOT_REACH_NOTICE)

    def _report_new_labels(self, items: list[_Item]) -> None:
        last_labels = self._last_labels
        self._last_labels = {item.identity: item.labels for item in items}
        if last_labels is None:
            return
        for item in items:
            new_labels = item.labels - last_labels.get(item.identity, frozenset())
            for label in self._labels:
                if label in new_labels:
                    self._notices.put(item.notice_for(label))


def _list_arguments(gh_command: str, repository: str, state: str) -> list[str]:
    return [
        gh_command,
        "list",
        "--repo",
        repository,
        "--state",
        state,
        "--limit",
        str(_ITEMS_PER_LIST),
        "--json",
        "number,title,labels,url",
    ]


def _short_command(arguments: Sequence[str]) -> str:
    """The command up to the name of the repository, which is what the owner has to check."""
    return " ".join(["gh", *arguments[:4]])

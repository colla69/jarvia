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
from pathlib import Path

from jarvia.notices import NoticeInbox, look_until, on_one_line, write_notice

DEFAULT_LABELS = ("on-dev", "needs-input")
DEFAULT_EVERY_SECONDS = 60

NEEDS_INPUT_LABEL = "needs-input"
LONGEST_TITLE = 80
CANNOT_REACH_NOTICE = "I cannot reach GitHub."

# In the state folder of the helper: the labels of the last round, and the notices not said yet.
SAVED_LABELS_NAME = "github-watch.json"
NOTICE_INBOX_NAME = "github-notices"
# More changes than these in the first round after a start become one notice, not a flood.
MOST_SINGLE_NOTICES_AFTER_A_START = 5
_MOST_NAMES_IN_A_SUMMARY = 5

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
    def saved_name(self) -> str:
        """The name of the item in the file of saved labels, such as `issue 12`."""
        return f"{self.kind} {self.number}"

    @property
    def link(self) -> str:
        return f"[{self.kind} {self.number}]({self.url})"

    def notice_for(self, label: str) -> str:
        return f"{_short_name(self.repository)}: {self.link}, {self._title_and_news(label)}."

    def summary_part_for(self, label: str) -> str:
        """The part of a summary notice for this single change. It has no URL, to stay short."""
        return f"{_short_name(self.repository)}: {self.saved_name}, {self._title_and_news(label)}"

    def _title_and_news(self, label: str) -> str:
        title = on_one_line(self.title)[:LONGEST_TITLE]
        news = "needs you" if label == NEEDS_INPUT_LABEL else f"is now {label}"
        return f"{title}, {news}"


@dataclass(frozen=True)
class _Change:
    """An item that got a watched label since the last round."""

    item: _Item
    label: str


@dataclass(frozen=True)
class _RepositoryLabels:
    """What one round saw of one repository: the labels it watched, and those of each item."""

    watched_labels: frozenset[str]
    labels_by_item: dict[str, frozenset[str]]

    def new_labels_of(self, item: _Item) -> frozenset[str]:
        """The labels of the item that this round watched but did not see on it."""
        known_labels = self.labels_by_item.get(item.saved_name, frozenset())
        return (item.labels & self.watched_labels) - known_labels


class GitHubWatch:
    """Asks GitHub for the labels every few seconds, in a thread of its own.

    Each round that works compares with the last round that worked. The first round after a
    start compares with the labels that the last instance saved in `state_folder`, so news from
    the time of a restart are told. Without saved labels, the first round only records them. A
    round in which any call fails counts as failed as a whole.

    A notice of a label waits in a file inbox in `state_folder` until it is said, so that a
    restart does not lose it.

    Example:
        watch = GitHubWatch(["owner/name"], ["on-dev"], 60, helper_folder / ".jarvia")
        watch.start()
        notice = watch.next_notice(timeout=0.2)
        watch.stop()
    """

    def __init__(
        self,
        repositories: Sequence[str],
        labels: Sequence[str],
        every_seconds: float,
        state_folder: Path,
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
        self._saved_labels_path = state_folder / SAVED_LABELS_NAME
        self._notice_folder = state_folder / NOTICE_INBOX_NAME
        self._notice_inbox = NoticeInbox(self._notice_folder)
        self._last_labels: dict[str, _RepositoryLabels] | None = None
        self._is_first_round = True
        self._is_failing = False
        self._failure_notices: queue.Queue[str] = queue.Queue()
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="github-watch", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def next_notice(self, timeout: float) -> str | None:
        return look_until(timeout, self._take_next_notice)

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

    def _take_next_notice(self) -> str | None:
        try:
            return self._failure_notices.get_nowait()
        except queue.Empty:
            return self._notice_inbox.next_notice(0)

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
        self._failure_notices.put(CANNOT_REACH_NOTICE)

    def _report_new_labels(self, items: list[_Item]) -> None:
        if self._is_first_round:
            self._last_labels = self._read_saved_labels()
        changes = self._changes_since_last_round(items)
        if self._is_first_round and len(changes) > MOST_SINGLE_NOTICES_AFTER_A_START:
            notices = [_summary_notice(changes)]
        else:
            notices = [change.item.notice_for(change.label) for change in changes]
        # Each notice is in the inbox before the labels are saved. A restart between the two
        # can then repeat a notice, but never lose one.
        for notice in notices:
            self._put_in_inbox(notice)
        self._last_labels = self._labels_of(items)
        self._is_first_round = False
        self._save_labels(self._last_labels)

    def _changes_since_last_round(self, items: list[_Item]) -> list[_Change]:
        if self._last_labels is None:
            return []
        changes = []
        for item in items:
            # A repository that the last round did not watch is only recorded.
            repository_labels = self._last_labels.get(item.repository)
            if repository_labels is None:
                continue
            new_labels = repository_labels.new_labels_of(item)
            changes.extend(_Change(item, label) for label in self._labels if label in new_labels)
        return changes

    def _labels_of(self, items: list[_Item]) -> dict[str, _RepositoryLabels]:
        watched_labels = frozenset(self._labels)
        labels = {
            repository: _RepositoryLabels(watched_labels, {}) for repository in self._repositories
        }
        for item in items:
            labels[item.repository].labels_by_item[item.saved_name] = item.labels & watched_labels
        return labels

    def _put_in_inbox(self, notice: str) -> None:
        try:
            self._notice_folder.parent.mkdir(parents=True, exist_ok=True)
            write_notice(self._notice_folder, notice)
        except OSError as error:
            logger.error("github_watch_notice_not_kept: %s", error)
            self._failure_notices.put(notice)

    def _read_saved_labels(self) -> dict[str, _RepositoryLabels] | None:
        """The labels that the last instance saved, or None if there are none to trust."""
        try:
            saved = json.loads(self._saved_labels_path.read_text(encoding="utf-8"))
            return {
                repository: _RepositoryLabels(
                    frozenset(entry["watched_labels"]),
                    {name: frozenset(labels) for name, labels in entry["labels_by_item"].items()},
                )
                for repository, entry in saved.items()
            }
        except FileNotFoundError:
            return None
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            # The first round then only records, as without the file.
            logger.error("github_watch_labels_not_readable: %s: %s", type(error).__name__, error)
            return None

    def _save_labels(self, labels: dict[str, _RepositoryLabels]) -> None:
        saved = {
            repository: {
                "watched_labels": sorted(repository_labels.watched_labels),
                "labels_by_item": {
                    name: sorted(item_labels)
                    for name, item_labels in repository_labels.labels_by_item.items()
                },
            }
            for repository, repository_labels in labels.items()
        }
        # Written beside and renamed, so the next start never reads half a file.
        unfinished_path = self._saved_labels_path.with_suffix(".tmp")
        try:
            self._saved_labels_path.parent.mkdir(parents=True, exist_ok=True)
            unfinished_path.write_text(json.dumps(saved), encoding="utf-8")
            os.replace(unfinished_path, self._saved_labels_path)
        except OSError as error:
            # The watch goes on. After a restart, the first round then only records.
            logger.error("github_watch_labels_not_saved: %s", error)


def _summary_notice(changes: list[_Change]) -> str:
    """One notice for many changes, such as `engine: 7 issues are now on-dev: issue 12, …`.

    The items are named without a URL. The inbox cuts a notice at `LONGEST_NOTICE`, and the
    links of two groups already pass it.
    """
    changes_by_group: dict[tuple[str, str], list[_Change]] = {}
    for change in changes:
        changes_by_group.setdefault((change.item.repository, change.label), []).append(change)
    parts = []
    for (repository, label), group in changes_by_group.items():
        if len(group) == 1:
            parts.append(group[0].item.summary_part_for(label))
            continue
        names = [change.item.saved_name for change in group[:_MOST_NAMES_IN_A_SUMMARY]]
        if len(group) > _MOST_NAMES_IN_A_SUMMARY:
            names.append("…")
        news = "need you" if label == NEEDS_INPUT_LABEL else f"are now {label}"
        things = _plural_of_kinds({change.item.kind for change in group})
        parts.append(f"{_short_name(repository)}: {len(group)} {things} {news}: {', '.join(names)}")
    return "; ".join(parts) + "."


def _plural_of_kinds(kinds: set[str]) -> str:
    if kinds == {"issue"}:
        return "issues"
    if kinds == {"pull request"}:
        return "pull requests"
    return "issues and pull requests"


def _short_name(repository: str) -> str:
    return repository.split("/")[-1]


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

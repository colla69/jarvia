"""Looks for a new version while `jarvia run` runs, and switches to it when the owner is idle."""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvia.notices import write_notice
from jarvia.phrases import varied
from jarvia.ports import Listener, Speaker
from jarvia.update import BuildFailed, UpdateError
from jarvia.update.builder import MOST_SUBJECT_LINES

UPDATING_LINES = (
    "Updating myself. Back in a moment.",
    "Time for an update. I will be right back.",
    "A new version of me is ready. Back shortly.",
)
FAILED_CHECK_LINE = "A new version did not pass its check, so I stay on this one."

# The owner counts as idle after this long without saying or typing anything.
QUIET_SECONDS_BEFORE_UPDATE = 60
# After this long, the update goes on even if the owner never became idle.
LONGEST_WAIT_SECONDS = 30 * 60
# How often the watcher looks again whether the owner is idle now.
IDLE_LOOK_SECONDS = 5
STOP_TIMEOUT_SECONDS = 2

logger = logging.getLogger(__name__)


class Clock(Protocol):
    def now(self) -> float:
        """Seconds from a fixed point. Only the difference between two calls counts."""
        ...

    def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


@dataclass(frozen=True)
class NewVersion:
    name: str
    # The first lines of all its commits that the running version lacks, the newest first.
    subject_lines: tuple[str, ...]


class OwnerActivity:
    """Knows whether an answer is under way, and when the owner last said or typed something."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        # The conversation may start with an answer of its own, before it listens.
        self._is_answering = True
        self._last_activity = clock.now()

    def owner_spoke(self) -> None:
        with self._lock:
            self._is_answering = True
            self._last_activity = self._clock.now()

    def answer_ended(self) -> None:
        # The quiet minute starts now, because the owner may answer the answer.
        with self._lock:
            self._is_answering = False
            self._last_activity = self._clock.now()

    def is_idle(self) -> bool:
        with self._lock:
            quiet_seconds = self._clock.now() - self._last_activity
            return not self._is_answering and quiet_seconds >= QUIET_SECONDS_BEFORE_UPDATE


class ActivityListener:
    """Passes on each utterance, and tells `OwnerActivity` about it.

    The conversation asks for the next utterance only after it answered the last one.
    """

    def __init__(self, listener: Listener, activity: OwnerActivity) -> None:
        self._listener = listener
        self._activity = activity

    def next_utterance(self) -> str | None:
        self._activity.answer_ended()
        utterance = self._listener.next_utterance()
        self._activity.owner_spoke()
        return utterance


class UpdateWatcher:
    """Builds the newest version on a schedule, and restarts into it when the owner is idle.

    `build_newest` returns the new version, or None when the running one is the newest.
    It raises `BuildFailed` when the new version cannot be installed or did not pass its
    self-check, and `UpdateError` when the check could not be done. `restart` switches to the
    new version and restarts the service.

    Example:
        watcher = UpdateWatcher(build, restart, window, speaking, activity, news_path, 900)
        watcher.start()
    """

    def __init__(
        self,
        build_newest: Callable[[], NewVersion | None],
        restart: Callable[[NewVersion], None],
        speaker: Speaker,
        speaking: threading.Lock,
        activity: OwnerActivity,
        news_path: Path,
        check_every_seconds: float,
        clock: Clock | None = None,
    ) -> None:
        self._build_newest = build_newest
        self._restart = restart
        self._speaker = speaker
        self._speaking = speaking
        self._activity = activity
        self._news_path = news_path
        self._check_every_seconds = check_every_seconds
        self._clock = clock or SystemClock()
        self._last_logged_problem: str | None = None
        self._failed_names_told: set[str] = set()
        self._failed_restart_names: set[str] = set()
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="update-watcher", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(STOP_TIMEOUT_SECONDS)

    def check_once(self) -> None:
        """Build the newest version, and if there is one, restart into it when the owner is idle."""
        try:
            new_version = self._build_newest()
        except BuildFailed as failure:
            self._log_problem_once(str(failure))
            self._tell_failed_check_once(failure.name)
            return
        except (UpdateError, OSError) as error:
            # Without a network, the owner hears nothing. The next round tries again.
            self._log_problem_once(str(error))
            return
        self._last_logged_problem = None
        # After a failed restart, the version is already `current` and starts next time.
        if new_version is None or new_version.name in self._failed_restart_names:
            return
        self._wait_until_idle()
        if self._must_stop.is_set():
            return
        self._switch_to(new_version)

    def _watch(self) -> None:
        while not self._must_stop.wait(self._check_every_seconds):
            try:
                self.check_once()
            except Exception:
                # The watcher must go on, and Jarvia works without it.
                logger.exception("update_check_crashed")

    def _wait_until_idle(self) -> None:
        deadline = self._clock.now() + LONGEST_WAIT_SECONDS
        while (
            not self._activity.is_idle()
            and self._clock.now() < deadline
            and not self._must_stop.is_set()
        ):
            self._clock.sleep(IDLE_LOOK_SECONDS)

    def _switch_to(self, new_version: NewVersion) -> None:
        # Holding the lock keeps a notice from starting while Jarvia goes away.
        with self._speaking:
            self._speaker.say(varied(UPDATING_LINES))
            write_news(self._news_path, new_version)
            try:
                self._restart(new_version)
            except Exception:
                self._failed_restart_names.add(new_version.name)
                logger.exception("update_restart_failed")

    def _tell_failed_check_once(self, name: str) -> None:
        if name in self._failed_names_told:
            return
        self._failed_names_told.add(name)
        with self._speaking:
            self._speaker.say(FAILED_CHECK_LINE)

    def _log_problem_once(self, problem: str) -> None:
        if problem == self._last_logged_problem:
            return
        self._last_logged_problem = problem
        logger.warning("update_check_failed: %s", problem)


def news_sentence(subject_lines: tuple[str, ...]) -> str:
    """What the new version says at its start, for example `Updated: fix: speak; and 2 more.`"""
    if not subject_lines:
        return "Updated."
    shown_lines = list(subject_lines[:MOST_SUBJECT_LINES])
    left_out_count = len(subject_lines) - len(shown_lines)
    if left_out_count:
        shown_lines.append(f"and {left_out_count} more")
    return f"Updated: {'; '.join(shown_lines)}."


def write_news(news_path: Path, new_version: NewVersion) -> None:
    """Leave the news for the new version: its name on the first line, the sentence after it."""
    sentence = news_sentence(new_version.subject_lines)
    news_path.write_text(f"{new_version.name}\n{sentence}\n", encoding="utf-8")


def report_news(news_path: Path, running_name: str, inbox_folder: Path) -> None:
    """Let the new version say once what changed, and remove the news.

    A version that the launcher went back to says nothing: the news are not about it.
    """
    try:
        name, sentence = news_path.read_text(encoding="utf-8").splitlines()[:2]
    except FileNotFoundError:
        return
    except ValueError:
        # A file cut short says nothing anybody can use.
        news_path.unlink()
        return
    if name == running_name:
        write_notice(inbox_folder, sentence)
    news_path.unlink()

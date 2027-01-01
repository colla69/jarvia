"""The tidy pass: a model reads the threads now and then and corrects where lines were filed.

It moves lines to the thread where they belong, merges two threads about the same thing and
renames a topic thread after what it is about now. It never deletes a line, and it never takes
a line out of `mail` or a session thread.
"""

import json
import logging
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from jarvia.claude_brain import environment_for_child_programs
from jarvia.claude_router import router_folder
from jarvia.sessions import same_name
from jarvia.thread_choice import is_new_title
from jarvia.threads import (
    GENERAL_THREAD,
    MAIL_THREAD,
    UPDATES_THREAD,
    LineAuthor,
    ThreadLine,
    lines_of,
    move_lines,
    rename_thread,
    threads,
)

# The model sees this many of the last lines of `general`, `updates` and each topic thread.
LINES_SHOWN = 40
# The model sees the lines of this many topic threads, the ones with the newest lines.
TOPIC_THREADS_SHOWN = 12
# A pass waits while the newest line of any thread is younger than this.
QUIET_SECONDS = 60
# The model has no tools, so a pass only reads what the question holds.
EMPTY_PLAN_ANSWER = '{"moves": [], "renames": []}'

_FIXED_TITLES = (MAIL_THREAD, UPDATES_THREAD, GENERAL_THREAD)
_SESSION_TITLE_START = "session "
_AUTHOR_NAMES = {LineAuthor.OWNER: "you", LineAuthor.JARVIA: "jarvia", LineAuthor.NOTICE: "notice"}
# Short, because a running pass can wait for the model, and nothing ends it. The thread dies
# with Jarvia.
_STOP_TIMEOUT_SECONDS = 1

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NumberedLine:
    number: int
    title: str
    line: ThreadLine


@dataclass(frozen=True)
class LineMove:
    lines: tuple[NumberedLine, ...]
    to_title: str


@dataclass(frozen=True)
class ThreadRename:
    from_title: str
    to_title: str


@dataclass(frozen=True)
class TidyPlan:
    moves: tuple[LineMove, ...] = ()
    renames: tuple[ThreadRename, ...] = ()


def is_topic_thread(title: str) -> bool:
    """Whether the thread is about a topic of free talk, and not a source or a session."""
    is_fixed = any(same_name(title, fixed_title) for fixed_title in _FIXED_TITLES)
    return not is_fixed and not title.lower().startswith(_SESSION_TITLE_START)


def tidy_prompt() -> str:
    """The instruction for the tidy pass."""
    return "\n".join(
        [
            "You tidy the threads of a voice assistant called Jarvia. Each line of talk or",
            "notice was filed in a thread when it was said, and some landed in the wrong one.",
            'In the lines, "you" is the owner who talks to Jarvia.',
            "You get the list of threads and numbered lines. Answer with one JSON object and",
            "nothing else, for example:",
            '{"moves": [{"lines": [1], "to": "session alpha-94"}],',
            ' "renames": [{"from": "holiday plan", "to": "june holiday"}]}',
            "Rules:",
            "- Move a line only when it clearly belongs to another thread. The target is a",
            "  title from the list or a new topic title.",
            f'- An update or service notice stays in "{UPDATES_THREAD}".',
            "- A question and its answer stay together.",
            "- Rename a topic thread when its title no longer says what it is about. To merge",
            "  two topics, rename one to the title of the other.",
            f'- Never rename "{MAIL_THREAD}", "{UPDATES_THREAD}", "{GENERAL_THREAD}" or a',
            f'  thread that starts with "{_SESSION_TITLE_START}", and never rename to them.',
            "- A new title has one to four words in lower case.",
            f"- When you are unsure, change nothing and answer {EMPTY_PLAN_ANSWER}.",
        ]
    )


def listed_titles(folder: Path) -> list[str]:
    """The titles that the question lists: the fixed ones and every thread there is."""
    titles = list(_FIXED_TITLES)
    for thread in threads(folder):
        if not any(same_name(thread.title, title) for title in titles):
            titles.append(thread.title)
    return titles


def tidy_question(folder: Path) -> tuple[str, list[NumberedLine]]:
    """The message to the model, and the lines that it numbers.

    The lines are the last ones of `general`, of `updates` and of the newest topic threads.
    `mail` and the session threads are listed by title only, as targets.
    """
    topic_titles = [thread.title for thread in threads(folder) if is_topic_thread(thread.title)]
    shown_titles = [GENERAL_THREAD, UPDATES_THREAD, *topic_titles[:TOPIC_THREADS_SHOWN]]
    numbered_lines = []
    for title in shown_titles:
        for line in lines_of(folder, title, LINES_SHOWN):
            numbered_lines.append(NumberedLine(len(numbered_lines) + 1, title, line))
    question_lines = [
        "Threads:",
        *[f"- {title}" for title in listed_titles(folder)],
        "Lines:",
        *[_question_line(numbered) for numbered in numbered_lines],
    ]
    return "\n".join(question_lines), numbered_lines


def parse_tidy_plan(
    answer: str, numbered_lines: Sequence[NumberedLine], titles: Sequence[str]
) -> TidyPlan:
    """The plan in the model's answer, without each entry that breaks a rule.

    An answer that is not such a JSON object gives an empty plan.

    Example:
        parse_tidy_plan('{"moves": [{"lines": [1], "to": "mail"}]}', lines, ["mail"])
    """
    try:
        content = json.loads(answer.strip())
    except json.JSONDecodeError:
        return TidyPlan()
    if not isinstance(content, dict):
        return TidyPlan()
    lines_by_number = {numbered.number: numbered for numbered in numbered_lines}
    moves = [
        move
        for entry in _entries(content, "moves")
        if (move := _line_move(entry, lines_by_number, titles)) is not None
    ]
    renames = [
        rename
        for entry in _entries(content, "renames")
        if (rename := _thread_rename(entry, titles)) is not None
    ]
    return TidyPlan(tuple(moves), tuple(renames))


def apply_tidy_plan(folder: Path, plan: TidyPlan) -> int:
    """Run the moves, then the renames. Return how many lines and threads changed."""
    moved_line_count = 0
    for move in plan.moves:
        for from_title in dict.fromkeys(numbered.title for numbered in move.lines):
            lines = [numbered.line for numbered in move.lines if numbered.title == from_title]
            moved_line_count += move_lines(folder, from_title, lines, move.to_title)
    renamed_thread_count = 0
    existing_titles = [thread.title for thread in threads(folder)]
    for rename in plan.renames:
        if any(same_name(rename.from_title, title) for title in existing_titles):
            rename_thread(folder, rename.from_title, rename.to_title)
            renamed_thread_count += 1
            existing_titles = [thread.title for thread in threads(folder)]
    logger.info(
        "threads_tidied moved_lines=%d renamed_threads=%d", moved_line_count, renamed_thread_count
    )
    return moved_line_count + renamed_thread_count


def ask_tidy_model(
    command: str,
    model: str,
    timeout_seconds: float,
    question: str,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> str | None:
    """The answer of the unmodified `claude` to the question, or None when it gave none."""
    command_line = [
        command,
        "-p",
        "--model",
        model,
        "--system-prompt",
        tidy_prompt(),
        "--tools",
        "",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        # Only the settings of the empty folder it runs in, as for the router.
        "--setting-sources",
        "project",
    ]
    try:
        finished = run(
            command_line,
            input=question,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            cwd=router_folder(),
            env=environment_for_child_programs(),
        )
    except subprocess.TimeoutExpired:
        logger.warning("tidy_model_timed_out seconds=%s", timeout_seconds)
        return None
    except OSError as error:
        logger.warning("tidy_model_not_started: %s", error)
        return None
    if finished.returncode != 0:
        logger.warning("tidy_model_failed exit_code=%d", finished.returncode)
        return None
    return finished.stdout


class ThreadTidying:
    """Runs a tidy pass at the start and then every `every_seconds`, in a thread of its own.

    A pass is skipped when no thread file changed since the last pass. It waits while the
    newest line of any thread is younger than `QUIET_SECONDS`, and tries again after that long.

    Example:
        tidying = ThreadTidying(folder, lambda question: ask(question), 900)
        tidying.start()
        tidying.stop()
    """

    def __init__(
        self,
        folder: Path,
        ask_model: Callable[[str], str | None],
        every_seconds: float,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._folder = folder
        self._ask_model = ask_model
        self._every_seconds = every_seconds
        self._now = now
        self._files_before_last_pass: tuple | None = None
        self._waits_for_quiet = False
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._tidy, name="thread-tidying", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def tidy_once(self) -> int:
        """Run one pass when it is due, and return how many lines and threads changed."""
        self._waits_for_quiet = False
        files_before_pass = self._thread_files()
        if files_before_pass == self._files_before_last_pass:
            return 0
        if self._someone_talks_now():
            self._waits_for_quiet = True
            return 0
        question, numbered_lines = tidy_question(self._folder)
        if not numbered_lines:
            self._files_before_last_pass = files_before_pass
            return 0
        titles = listed_titles(self._folder)
        answer = self._ask_model(question)
        if answer is None:
            # The next pass asks again.
            return 0
        plan = parse_tidy_plan(answer, numbered_lines, titles)
        changed_count = apply_tidy_plan(self._folder, plan)
        # The state before the model's answer, so that a line filed while the model thinks starts
        # the next pass. After a change, that next pass also runs, and finds little to do.
        self._files_before_last_pass = files_before_pass
        return changed_count

    def _tidy(self) -> None:
        while True:
            try:
                self.tidy_once()
            except Exception:
                # The threads only stay as they were filed.
                logger.exception("threads_not_tidied")
            wait_seconds = QUIET_SECONDS if self._waits_for_quiet else self._every_seconds
            if self._must_stop.wait(wait_seconds):
                return

    def _thread_files(self) -> tuple:
        """The name, size and change time of each thread file."""
        if not self._folder.is_dir():
            return ()
        file_states = []
        for path in self._folder.glob("*.jsonl"):
            try:
                status = path.stat()
            except FileNotFoundError:
                continue
            file_states.append((path.name, status.st_size, status.st_mtime_ns))
        return tuple(sorted(file_states))

    def _someone_talks_now(self) -> bool:
        newest_times = [thread.newest_line.said_at for thread in threads(self._folder)]
        if not newest_times:
            return False
        return (self._now() - max(newest_times)).total_seconds() < QUIET_SECONDS


def _question_line(numbered: NumberedLine) -> str:
    line = numbered.line
    said_at = line.said_at.strftime("%H:%M")
    author = _AUTHOR_NAMES[line.author]
    return f"{numbered.number} | {numbered.title} | {said_at} {author}: {line.text}"


def _entries(content: dict, key: str) -> list[dict]:
    entries = content.get(key)
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def _line_move(
    entry: dict, lines_by_number: dict[int, NumberedLine], titles: Sequence[str]
) -> LineMove | None:
    numbers = entry.get("lines")
    if not isinstance(numbers, list) or not numbers:
        return None
    # In Python, true and false count as numbers too.
    if not all(isinstance(number, int) and not isinstance(number, bool) for number in numbers):
        return None
    if not all(number in lines_by_number for number in numbers):
        return None
    to_title = _move_target(entry.get("to"), titles)
    if to_title is None:
        return None
    return LineMove(tuple(lines_by_number[number] for number in dict.fromkeys(numbers)), to_title)


def _thread_rename(entry: dict, titles: Sequence[str]) -> ThreadRename | None:
    from_title = _existing_title(entry.get("from"), titles)
    if from_title is None or not is_topic_thread(from_title):
        return None
    to_title = _rename_target(entry.get("to"), titles)
    if to_title is None or same_name(to_title, from_title):
        return None
    return ThreadRename(from_title, to_title)


def _move_target(title: object, titles: Sequence[str]) -> str | None:
    """The title of an existing thread, or a new title that follows the rule of new titles."""
    existing_title = _existing_title(title, titles)
    if existing_title is not None:
        return existing_title
    if isinstance(title, str) and is_new_title(title.strip()):
        return title.strip()
    return None


def _rename_target(title: object, titles: Sequence[str]) -> str | None:
    """A move target that is a topic thread: never `mail`, `updates`, `general` or a session."""
    target = _move_target(title, titles)
    return target if target is not None and is_topic_thread(target) else None


def _existing_title(title: object, titles: Sequence[str]) -> str | None:
    if not isinstance(title, str):
        return None
    matches = [existing for existing in titles if same_name(existing, title)]
    return matches[0] if matches else None

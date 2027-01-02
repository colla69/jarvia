"""The question to the small model: which thread does a line of the owner belong to?

The model picks a thread from a list, starts a new one for a new topic, or picks `general`.
Any answer that breaks the rules gives `general`.
"""

import json
import re
from collections.abc import Sequence

from jarvia.sessions import same_name
from jarvia.threads import (
    GENERAL_THREAD,
    MAIL_THREAD,
    UPDATES_THREAD,
    LineAuthor,
    TalkLine,
    Thread,
)

# The model sees this many threads, the ones with the newest lines.
THREADS_SHOWN = 12
# The model sees this many of the newest lines of the talk, over all threads.
TALK_LINES_SHOWN = 4
NEW_THREAD = "new"
LONGEST_NEW_TITLE_WORDS = 4

# These threads belong to their sources, so the model never makes one up.
_RESERVED_TITLES = (MAIL_THREAD, UPDATES_THREAD, GENERAL_THREAD)
_SESSION_TITLE_START = "session "
_NEW_TITLE_PATTERN = re.compile(r"[a-z0-9]+( [a-z0-9]+)*")
_TALK_SPEAKERS = {
    LineAuthor.OWNER: "owner",
    LineAuthor.JARVIA: "Jarvia",
    LineAuthor.NOTICE: "notice",
}


def thread_prompt() -> str:
    """The instruction for the thread question."""
    return "\n".join(
        [
            "You file each line that the owner says to a voice assistant called Jarvia in the",
            "thread of its topic. You get the line, a list of threads, each with its title and its",
            "newest line, and the talk so far: the newest lines of the owner and of Jarvia, each",
            "with the title of its thread. Answer with one line of JSON and nothing else:",
            '- {"thread": "mail"} with a title from the list, when the line goes on that topic.',
            '- {"thread": "new", "title": "holiday plan"} when the line starts a new topic. The',
            "  title has one to four words in lower case. It is never "
            + ", ".join(f'"{title}"' for title in _RESERVED_TITLES)
            + f', and it never starts with "{_SESSION_TITLE_START}".',
            f'- {{"thread": "{GENERAL_THREAD}"}} only for small talk that follows nothing.',
            'A line that names no topic of its own, or that points back, such as with "that",',
            '"it", "my question", "the answer", "do it" or "one more thing", goes to the thread',
            "of the newest line of the talk.",
            "When you are unsure, pick the thread of the newest line of the talk.",
        ]
    )


def thread_question(line: str, threads: Sequence[Thread], talk: Sequence[TalkLine] = ()) -> str:
    """The message to the model for one line, with the newest threads and the talk so far.

    Example:
        thread_question("Where is the answer?", threads(folder), newest_talk(folder, 4))
    """
    shown_threads = list(threads)[:THREADS_SHOWN]
    shown_titles = [thread.title for thread in shown_threads]
    thread_lines = [f"- {thread.title}: {thread.newest_line.text}" for thread in shown_threads]
    # The mail and the updates can be chosen before their first line.
    thread_lines += [
        f"- {title}: (no lines yet)"
        for title in (MAIL_THREAD, UPDATES_THREAD)
        if not any(same_name(title, shown_title) for shown_title in shown_titles)
    ]
    talk_lines = [
        f"- [{talk_line.title}] {_TALK_SPEAKERS[talk_line.line.author]}: {talk_line.line.text}"
        for talk_line in list(talk)[-TALK_LINES_SHOWN:]
    ]
    talk_part = ["Talk so far:", *talk_lines] if talk_lines else []
    return "\n".join(["Threads:", *thread_lines, *talk_part, f"Line: {line}"])


def choosable_titles(threads: Sequence[Thread]) -> list[str]:
    """The titles that the model may pick for the question that `thread_question` builds."""
    titles = [thread.title for thread in list(threads)[:THREADS_SHOWN]]
    return [*titles, MAIL_THREAD, UPDATES_THREAD, GENERAL_THREAD]


def parse_thread_choice(answer: str, titles: Sequence[str]) -> str:
    """The title of the thread in the model's answer, or `GENERAL_THREAD` if it is of no use.

    Example:
        parse_thread_choice('{"thread": "Mail"}', ["mail", "session alpha"])  # "mail"
        parse_thread_choice('{"thread": "new", "title": "holiday plan"}', [])  # "holiday plan"
    """
    try:
        content = json.loads(answer.strip())
    except json.JSONDecodeError:
        return GENERAL_THREAD
    if not isinstance(content, dict) or not isinstance(content.get("thread"), str):
        return GENERAL_THREAD
    chosen = content["thread"]
    if chosen == NEW_THREAD:
        return _new_title(content.get("title"))
    matches = [title for title in titles if same_name(title, chosen)]
    return matches[0] if matches else GENERAL_THREAD


def is_new_title(title: str) -> bool:
    """Whether a model may give a new thread this title.

    Example:
        is_new_title("holiday plan")  # True
        is_new_title("session alpha")  # False
    """
    return (
        _NEW_TITLE_PATTERN.fullmatch(title) is not None
        and len(title.split(" ")) <= LONGEST_NEW_TITLE_WORDS
        and title not in _RESERVED_TITLES
        and not title.startswith(_SESSION_TITLE_START)
        and title != _SESSION_TITLE_START.strip()
    )


def _new_title(title: object) -> str:
    if not isinstance(title, str):
        return GENERAL_THREAD
    title = title.strip()
    return title if is_new_title(title) else GENERAL_THREAD

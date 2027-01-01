"""`jarvia thread`: add a line to a thread of what happened, list, show or delete threads."""

import argparse
import sys

from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.helper import HelperError, helper_folder
from jarvia.threads import (
    THREADS_FOLDER_NAME,
    LineAuthor,
    Thread,
    ThreadLine,
    add_line,
    delete_thread,
    lines_of,
    threads,
)

EXIT_THREAD_ERROR = 1
DEFAULT_LINES_SHOWN = 20
_AUTHOR_NAMES = [author.value for author in LineAuthor]


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("thread", help="keep what happened in threads by context")
    # No --config, for the same reason as `jarvia board`: the helper may write files in its own
    # folder, so it could choose the config.
    actions = parser.add_subparsers(dest="action", title="actions")
    adding = actions.add_parser("add", help="add one line to the thread with this title")
    adding.add_argument("title", help="the title of the thread, in quotes if it has spaces")
    # Checked in `run` and not with `choices`, so a wrong author gives one line and exit code 1.
    adding.add_argument("author", help=f"who said it: {', '.join(_AUTHOR_NAMES)}")
    adding.add_argument("text", nargs="+", help="what was said")
    actions.add_parser("list", help="print one line for each thread, the newest first")
    showing = actions.add_parser("show", help="print the last lines of the thread with this title")
    showing.add_argument("title", help="the title of the thread, in quotes if it has spaces")
    showing.add_argument(
        "--lines", type=int, default=DEFAULT_LINES_SHOWN, help="how many lines to print"
    )
    deleting = actions.add_parser("delete", help="delete the thread with this title for good")
    deleting.add_argument("title", help="the title of the thread, in quotes if it has spaces")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    """Run one thread action. `list` and `show` print; `add` and `delete` print nothing."""
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    if arguments.action == "add" and arguments.author not in _AUTHOR_NAMES:
        print(
            f'Unknown author "{arguments.author}", use one of: {", ".join(_AUTHOR_NAMES)}',
            file=sys.stderr,
        )
        return EXIT_THREAD_ERROR

    try:
        folder = helper_folder() / THREADS_FOLDER_NAME
        if arguments.action == "add":
            add_line(
                folder, arguments.title, LineAuthor(arguments.author), " ".join(arguments.text)
            )
        elif arguments.action == "list":
            for thread in threads(folder):
                print(_thread_line(thread))
        elif arguments.action == "delete":
            delete_thread(folder, arguments.title)
        else:
            for line in lines_of(folder, arguments.title, arguments.lines):
                print(_shown_line(line))
    except (HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_THREAD_ERROR
    return EXIT_OK


def _thread_line(thread: Thread) -> str:
    return f"{thread.title}  {thread.newest_line.said_at:%H:%M}  {thread.newest_line.text}"


def _shown_line(line: ThreadLine) -> str:
    return f"{line.said_at:%H:%M} {line.author.value}: {line.text}"

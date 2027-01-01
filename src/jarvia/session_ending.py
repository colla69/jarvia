"""Stops one Claude Code session of this machine, when the owner deletes its card."""

import logging
import os
import signal
import subprocess
from collections.abc import Callable, Collection
from enum import Enum
from pathlib import Path

from jarvia.local_sessions import RunningSession, comparable_folder, read_running_sessions
from jarvia.sessions import same_name

STOP_TIMEOUT_SECONDS = 15

logger = logging.getLogger(__name__)


class EndResult(Enum):
    STOPPED = "stopped"
    NOT_ON_THIS_MACHINE = "not-on-this-machine"
    COULD_NOT_STOP = "could-not-stop"


def end_session(
    name: str,
    command: str,
    own_folders: Collection[Path],
    read_sessions: Callable[[str], list[RunningSession] | None] = read_running_sessions,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    end_process: Callable[[int, int], None] = os.kill,
) -> EndResult:
    """Ask each running session with this name to stop. Jarvia's own sessions are never stopped.

    `command` is the `claude` command of the `[brain]` settings. A session whose folder is one
    of `own_folders` counts as not found. The session gets SIGTERM, never SIGKILL.

    Example:
        result = end_session("alpha", "claude", own_folders=[helper_folder()])
    """
    sessions = read_sessions(command)
    if sessions is None:
        logger.error("session_not_stopped: name=%s reason=list not readable", name)
        return EndResult.COULD_NOT_STOP
    own = {comparable_folder(folder) for folder in own_folders}
    matching = [
        session
        for session in sessions
        if same_name(session.name, name) and comparable_folder(session.folder) not in own
    ]
    if not matching:
        return EndResult.NOT_ON_THIS_MACHINE
    all_stopped = True
    for session in matching:
        if not _stop(session, command, run, end_process):
            all_stopped = False
    return EndResult.STOPPED if all_stopped else EndResult.COULD_NOT_STOP


def _stop(
    session: RunningSession,
    command: str,
    run: Callable[..., subprocess.CompletedProcess],
    end_process: Callable[[int, int], None],
) -> bool:
    if session.process_id is not None:
        return _send_sigterm(session, end_process)
    if session.background_id is not None:
        return _stop_in_background(session, command, run)
    logger.error("session_not_stopped: name=%s reason=no pid and no id", session.name)
    return False


def _send_sigterm(session: RunningSession, end_process: Callable[[int, int], None]) -> bool:
    try:
        end_process(session.process_id, signal.SIGTERM)
    except ProcessLookupError:
        # Gone already, which is what the owner wanted.
        return True
    except OSError as error:
        logger.error(
            "session_not_stopped: name=%s reason=%s", session.name, type(error).__name__
        )
        return False
    return True


def _stop_in_background(
    session: RunningSession, command: str, run: Callable[..., subprocess.CompletedProcess]
) -> bool:
    # `claude stop` keeps the conversation of a background session.
    try:
        finished = run(
            [command, "stop", session.background_id],
            capture_output=True,
            text=True,
            timeout=STOP_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as error:
        logger.error(
            "session_not_stopped: name=%s reason=%s", session.name, type(error).__name__
        )
        return False
    if finished.returncode != 0:
        logger.error(
            "session_not_stopped: name=%s reason=exit code %s", session.name, finished.returncode
        )
        return False
    return True

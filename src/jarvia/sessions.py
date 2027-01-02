"""Opens, lists and stops Claude Code sessions with Remote Control in the owner's projects.

A session runs `claude remote-control` in a project folder, so the owner can also reach it
from the Claude app. Jarvia remembers each session it started by a pid file in the helper
folder. See https://code.claude.com/docs/en/remote-control.
"""

import difflib
import json
import os
import signal
import subprocess
from pathlib import Path

from jarvia.claude_brain import BrainChoice, environment_for_child_programs
from jarvia.settings.brain import EFFORT_LEVELS, is_usable_model

PROJECTS_FILE_NAME = "projects.txt"
SESSIONS_FOLDER_NAME = "sessions"
CLOSEST_NAMES_TO_SHOW = 5
# Claude Code refuses `max` as `effortLevel` in a settings file; only `/effort` sets it.
SESSION_EFFORT_LEVELS = tuple(level for level in EFFORT_LEVELS if level != "max")

# Without a trusted folder or an answer to its first questions, `claude remote-control` ends
# right after its start. A session that still runs after this time counts as open.
STARTUP_WAIT_SECONDS = 5

# A spoken name has spaces where a folder name may have a dash, an underscore or nothing.
_IGNORED_IN_NAMES = str.maketrans("", "", " -_")


class SessionError(Exception):
    """A session cannot be opened or stopped. The message is one line for the owner."""


class NoProjectFolders(SessionError):
    def __init__(self) -> None:
        super().__init__(
            "I do not know your project folders yet. "
            f"Add them to {PROJECTS_FILE_NAME} in the helper folder."
        )


class SessionEndedAtOnce(SessionError):
    def __init__(self, session_name: str, reason: str) -> None:
        super().__init__(f"The session in {session_name} ended at once: {reason}")


class ProjectNotFound(SessionError):
    """No project fits the name, or several do. The message names the closest folders."""


class UnknownSession(SessionError):
    """Jarvia started no running session by that name. The message names the running ones."""


class RefusedChoice(SessionError):
    """A model or an effort that a new session cannot get. The message says why."""


class SessionAlreadyRunning(Exception):
    """The project already has a session that Jarvia started. The message is the folder name."""


def find_project(name: str, helper_folder: Path) -> Path:
    """The one project folder whose name fits `name`. It never guesses between several."""
    projects = _projects(helper_folder)
    if not projects:
        raise NoProjectFolders()
    matches = [project for project in projects if same_name(project.name, name)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        names = ", ".join(sorted(project.name for project in matches))
        raise ProjectNotFound(f"Several projects fit {name}: {names}. Which one do you mean?")
    closest = _closest_names(name, [project.name for project in projects])
    raise ProjectNotFound(f"No project is called {name}. The closest are: {', '.join(closest)}.")


def open_session(
    name: str, helper_folder: Path, command: str, choice: BrainChoice | None = None
) -> str:
    """Start a Remote Control session in the project that fits `name`, and return its name.

    The session runs on after Jarvia ends. It gets no permission mode, so it asks the owner
    in the usual way. A `choice` with a model or an effort reaches the session through a
    settings file in the sessions folder, because `claude remote-control` takes no `--model`.
    """
    choice = BrainChoice() if choice is None else choice
    _refuse_unusable(choice)
    project = find_project(name, helper_folder)
    if project.name in running_sessions(helper_folder):
        raise SessionAlreadyRunning(project.name)
    sessions_folder = helper_folder / SESSIONS_FOLDER_NAME
    sessions_folder.mkdir(exist_ok=True)
    settings_arguments = _write_settings_file(helper_folder, project.name, choice)
    log_path = sessions_folder / f"{project.name}.log"
    with log_path.open("ab") as log:
        start_of_output = log.tell()
        process = subprocess.Popen(
            [command, "remote-control", "--name", project.name, *settings_arguments],
            cwd=project,
            env=environment_for_child_programs(),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    # Written before the wait, so that the session is known even if Jarvia ends meanwhile.
    pid_file = _pid_file(helper_folder, project.name)
    pid_file.write_text(f"{process.pid}\n")
    if _ends_within(process, STARTUP_WAIT_SECONDS):
        # The log stays: it holds the whole reason.
        pid_file.unlink(missing_ok=True)
        raise SessionEndedAtOnce(project.name, _last_line(log_path, start_of_output))
    return project.name


def running_sessions(helper_folder: Path) -> list[str]:
    """The names of the sessions that Jarvia started and that still run.

    The files of a session that has ended are removed.
    """
    sessions_folder = helper_folder / SESSIONS_FOLDER_NAME
    running = []
    for pid_file in sorted(sessions_folder.glob("*.pid")):
        if _is_alive(_recorded_pid(pid_file)):
            running.append(pid_file.stem)
        else:
            pid_file.unlink(missing_ok=True)
            pid_file.with_suffix(".log").unlink(missing_ok=True)
            _settings_file(helper_folder, pid_file.stem).unlink(missing_ok=True)
    return running


def stop_session(name: str, helper_folder: Path) -> str:
    """End the running session that fits `name`, and return its name."""
    running = running_sessions(helper_folder)
    matches = [session for session in running if same_name(session, name)]
    if len(matches) != 1:
        names = ", ".join(running) or "none"
        raise UnknownSession(f"No session that I started is called {name}. Running: {names}.")
    pid_file = _pid_file(helper_folder, matches[0])
    pid = _recorded_pid(pid_file)
    if pid is not None:
        os.kill(pid, signal.SIGTERM)
    pid_file.unlink(missing_ok=True)
    # Claude Code reads the file only at its start, so the session no longer needs it.
    _settings_file(helper_folder, matches[0]).unlink(missing_ok=True)
    return matches[0]


def _refuse_unusable(choice: BrainChoice) -> None:
    if not is_usable_model(choice.model):
        raise RefusedChoice(
            f"I cannot use the model {choice.model}. A model name holds only letters, digits, "
            "'.', '-', '_', '[' and ']', and does not start with '-'."
        )
    if choice.effort and choice.effort not in SESSION_EFFORT_LEVELS:
        raise RefusedChoice(
            f"A session that I open takes the effort {', '.join(SESSION_EFFORT_LEVELS)}, "
            f"not {choice.effort}."
        )


def _write_settings_file(helper_folder: Path, session_name: str, choice: BrainChoice) -> list[str]:
    """Write the settings of the session, and give the arguments that pass them on.

    Without a model and an effort, no file is left, and the command line stays as before.
    """
    settings_file = _settings_file(helper_folder, session_name)
    settings = {}
    if choice.model:
        settings["model"] = choice.model
    if choice.effort:
        settings["effortLevel"] = choice.effort
    if not settings:
        settings_file.unlink(missing_ok=True)
        return []
    settings_file.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return ["--settings", str(settings_file)]


def _settings_file(helper_folder: Path, session_name: str) -> Path:
    return helper_folder / SESSIONS_FOLDER_NAME / f"{session_name}.settings.json"


def _ends_within(process: subprocess.Popen, seconds: float) -> bool:
    try:
        process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return False
    return True


def _last_line(log_path: Path, start_of_output: int) -> str:
    """The last line with text that the session wrote after `start_of_output`."""
    output = log_path.read_bytes()[start_of_output:].decode("utf-8", errors="replace")
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[-1] if lines else "it gave no reason"


def _projects(helper_folder: Path) -> list[Path]:
    projects = []
    for parent in _project_parent_folders(helper_folder):
        if parent.is_dir():
            projects.extend(_visible_folders_in(parent))
    return projects


def _visible_folders_in(parent: Path) -> list[Path]:
    return [
        child for child in parent.iterdir() if child.is_dir() and not child.name.startswith(".")
    ]


def _project_parent_folders(helper_folder: Path) -> list[Path]:
    try:
        text = (helper_folder / PROJECTS_FILE_NAME).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except UnicodeDecodeError as error:
        raise SessionError(
            f"I cannot read {PROJECTS_FILE_NAME} in the helper folder. Save it as UTF-8 text."
        ) from error
    lines = [line.strip() for line in text.splitlines()]
    # os.path.expanduser never raises for an unknown "~user", but Path.expanduser does.
    return [Path(os.path.expanduser(line)) for line in lines if line and not line.startswith("#")]


def same_name(folder_name: str, spoken_name: str) -> bool:
    """Whether a spoken name means this name, ignoring case, spaces, dashes and underscores."""
    return comparable_name(folder_name) == comparable_name(spoken_name)


def comparable_name(name: str) -> str:
    """The name without case, spaces, dashes and underscores: two names are the same if equal."""
    return name.casefold().translate(_IGNORED_IN_NAMES)


def _closest_names(name: str, folder_names: list[str]) -> list[str]:
    def likeness(folder_name: str) -> float:
        return difflib.SequenceMatcher(
            None, comparable_name(name), comparable_name(folder_name)
        ).ratio()

    return sorted(folder_names, key=likeness, reverse=True)[:CLOSEST_NAMES_TO_SHOW]


def _pid_file(helper_folder: Path, session_name: str) -> Path:
    return helper_folder / SESSIONS_FOLDER_NAME / f"{session_name}.pid"


def _recorded_pid(pid_file: Path) -> int | None:
    try:
        return int(pid_file.read_text())
    except (OSError, ValueError):
        return None


def _is_alive(pid: int | None) -> bool:
    """Whether the process still runs and is the session that Jarvia started.

    After a restart of the machine, the same number may belong to another program. Each
    session leads its own process group, so checking the group makes such a mix-up less likely.
    """
    if pid is None or pid <= 0:
        return False
    try:
        return os.getpgid(pid) == pid
    except (ProcessLookupError, PermissionError):
        return False

"""The `jarvia` command."""

import argparse
import contextlib
import logging
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Protocol

from jarvia import __version__
from jarvia.abilities import plugin_folder
from jarvia.announcer import Announcer
from jarvia.autostart import AutostartError, AutostartStatus, system_autostart
from jarvia.character import character_prompt
from jarvia.chat_screen import ChatScreen
from jarvia.claude_brain import ClaudeBrain
from jarvia.config import (
    EXAMPLE_CONFIG,
    EXIT_CONFIG_ERROR,
    Config,
    ConfigError,
    WatchConfig,
    default_config_path,
    load_config,
)
from jarvia.confirmation import record_utterance
from jarvia.conversation import run_conversation
from jarvia.github_watch import GitHubWatch
from jarvia.guard import settings_with_guard
from jarvia.helper import HelperError, ensure_helper_folder, needs_survey
from jarvia.notices import (
    INBOX_FOLDER_NAME,
    NOTICE_LOG_NAME,
    NoticeInbox,
    SeveralSources,
    write_notice,
)
from jarvia.ports import Brain, Listener, NoticeSource, Speaker
from jarvia.sessions import (
    SessionAlreadyRunning,
    SessionError,
    open_session,
    running_sessions,
    stop_session,
)
from jarvia.text_io import LineListener, PrintSpeaker

EXIT_OK = 0
EXIT_HELPER_ERROR = 2
EXIT_SESSION_ERROR = 1
EXIT_NOTIFY_ERROR = 1
EXIT_NOT_RUNNING = 1
EXIT_SERVICE_ERROR = 1

ALREADY_RUNNING_LINE = "Jarvia is already running."
NOT_RUNNING_LINE = "Jarvia is not running. Start it with: jarvia run"

# The brain gets this before the owner says anything. It starts the `survey` skill.
SURVEY_REQUEST = "This is the first start on this machine. Run the survey."


logger = logging.getLogger(__name__)


class ClosableBrain(Brain, Protocol):
    def close(self) -> None: ...


BrainFactory = Callable[[Config], ClosableBrain]


class DeskWindow(Listener, Speaker, Protocol):
    """The window of `jarvia run`, as the conversation sees it."""

    def report_brain_failure(self) -> None: ...


def create_claude_brain(config: Config) -> ClaudeBrain:
    return ClaudeBrain(
        config.brain.folder,
        config.brain.command,
        (
            "--settings",
            settings_with_guard(config.brain.folder),
            "--plugin-dir",
            str(plugin_folder()),
            *config.brain.extra_args,
        ),
        system_prompt=character_prompt(config.character.name, config.character.address),
    )


def main(argv: list[str] | None = None, create_brain: BrainFactory = create_claude_brain) -> int:
    parser = _argument_parser()
    arguments = parser.parse_args(argv)
    if arguments.subcommand == "chat":
        return _chat(arguments.config or default_config_path(), create_brain)
    if arguments.subcommand == "run":
        return _run(arguments.config or default_config_path(), create_brain)
    if arguments.subcommand == "show":
        return _show()
    if arguments.subcommand == "notify":
        return _notify(" ".join(arguments.text), arguments.config or default_config_path())
    if arguments.subcommand == "session" and arguments.action is not None:
        return _session(arguments.action, arguments.name, default_config_path())
    if arguments.subcommand == "service" and arguments.action is not None:
        return _service(arguments.action)
    parser.print_help()
    return EXIT_OK


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvia",
        description="A voice in front of your Claude Code sessions.",
    )
    parser.add_argument("--version", action="version", version=f"jarvia {__version__}")
    subcommands = parser.add_subparsers(dest="subcommand", title="commands")
    chat = subcommands.add_parser("chat", help="type questions and read the answers")
    _add_config_option(chat)
    run = subcommands.add_parser(
        "run", help="run in the background, with a tray icon and a text window"
    )
    _add_config_option(run)
    subcommands.add_parser("show", help="bring the window of the running Jarvia to the front")
    notify = subcommands.add_parser("notify", help="make the running chat say a text")
    notify.add_argument("text", nargs="+", help="what to say")
    _add_config_option(notify)
    session = subcommands.add_parser(
        "session", help="open, list or stop a Claude Code session with Remote Control"
    )
    # The session actions take no --config. The helper may write files in its own folder,
    # so a config that it chose could name any program as the command, or a pid file that
    # points at any process.
    actions = session.add_subparsers(dest="action", title="actions")
    for action, help_text in [
        ("open", "open a session in the project with this name"),
        ("stop", "stop the session in the project with this name"),
    ]:
        action_parser = actions.add_parser(action, help=help_text)
        action_parser.add_argument("name", nargs="+", help="the name of the project")
    listing = actions.add_parser("list", help="name the sessions that Jarvia started")
    listing.set_defaults(name=[])
    service = subcommands.add_parser("service", help="start Jarvia when you log in, or stop that")
    service_actions = service.add_subparsers(dest="action", title="actions")
    service_actions.add_parser("install", help="start Jarvia now and at each login")
    service_actions.add_parser("uninstall", help="stop Jarvia and no longer start it at login")
    service_actions.add_parser("status", help="say whether Jarvia starts at login and runs")
    return parser


def _add_config_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        type=Path,
        metavar="PATH",
        help="the config file to use instead of the default one",
    )


def _notify(text: str, config_path: Path) -> int:
    try:
        folder = load_config(config_path).brain.folder
        if not folder.is_dir():
            print(f"There is no helper folder {folder}. Run `jarvia chat` first.", file=sys.stderr)
            return EXIT_NOTIFY_ERROR
        write_notice(folder / INBOX_FOLDER_NAME, text)
    except (ConfigError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_NOTIFY_ERROR
    return EXIT_OK


def _session(action: str, name_words: list[str], config_path: Path) -> int:
    """Run one session action and print the line for the brain to say."""
    name = " ".join(name_words)
    try:
        brain = load_config(config_path).brain
        if action == "open":
            line = f"Opened a session in {open_session(name, brain.folder, brain.command)}."
        elif action == "stop":
            line = f"Stopped the session in {stop_session(name, brain.folder)}."
        else:
            line = _running_sessions_line(running_sessions(brain.folder))
    except SessionAlreadyRunning as error:
        line = f"A session in {error} is already running."
    except (ConfigError, SessionError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_SESSION_ERROR
    print(line)
    return EXIT_OK


def _running_sessions_line(names: list[str]) -> str:
    if not names:
        return "No session that I started is running."
    return f"Running sessions that I started: {', '.join(names)}."


def _service(action: str) -> int:
    try:
        autostart = system_autostart()
        if action == "install":
            autostart.install()
            line = "Jarvia now starts when you log in."
        elif action == "uninstall":
            autostart.uninstall()
            line = "Jarvia no longer starts by itself."
        else:
            line = _service_status_line(autostart.status())
    except (AutostartError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_SERVICE_ERROR
    print(line)
    return EXIT_OK


def _service_status_line(status: AutostartStatus) -> str:
    starts = "starts" if status.is_installed else "does not start"
    runs = "is running" if status.is_running else "is not running"
    joining_word = "and" if status.is_installed == status.is_running else "but"
    return f"Jarvia {starts} when you log in, {joining_word} the service {runs}."


def _chat(config_path: Path, create_brain: BrainFactory) -> int:
    try:
        config = _ready_config(config_path)
    except _StartFailed as failure:
        print(failure.message, end="", file=sys.stderr)
        return failure.exit_code

    listener, speaker = _chat_listener_and_speaker(config.character.name)
    # Ctrl+C is a normal way to end the chat, so it is not an error.
    with contextlib.suppress(KeyboardInterrupt):
        _converse(config, create_brain, listener, speaker)
    return EXIT_OK


def _run(config_path: Path, create_brain: BrainFactory) -> int:
    # Qt loads only here, so `chat` still works on a machine where Qt cannot load.
    from jarvia.desk.app import run_desk, show_running_jarvia, show_start_error

    if show_running_jarvia():
        print(ALREADY_RUNNING_LINE)
        return EXIT_OK

    try:
        config = _ready_config(config_path)
    except _StartFailed as failure:
        print(failure.message, end="", file=sys.stderr)
        show_start_error(failure.message)
        return failure.exit_code

    def converse(window: DeskWindow) -> None:
        _converse(
            config, create_brain, window, window, on_brain_failure=window.report_brain_failure
        )

    return run_desk(config.character.name, config.brain.folder, converse)


def _show() -> int:
    from jarvia.desk.app import show_running_jarvia

    if show_running_jarvia():
        return EXIT_OK
    print(NOT_RUNNING_LINE, file=sys.stderr)
    return EXIT_NOT_RUNNING


class _StartFailed(Exception):
    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code


def _ready_config(config_path: Path) -> Config:
    """Load the config and make sure that the helper folder exists.

    Raise `_StartFailed` with the lines to show the owner, each ending in a line break.
    """
    try:
        config = load_config(config_path)
    except ConfigError as error:
        raise _StartFailed(
            f"{error}\nWrite your settings to {config_path}, for example:\n{EXAMPLE_CONFIG}",
            EXIT_CONFIG_ERROR,
        ) from error

    try:
        folder_is_new = ensure_helper_folder(config.brain.folder)
    except HelperError as error:
        raise _StartFailed(f"{error}\n", EXIT_HELPER_ERROR) from error
    if folder_is_new:
        print(f"Created the helper folder {config.brain.folder}.", file=sys.stderr)
    return config


def _converse(
    config: Config,
    create_brain: BrainFactory,
    listener: Listener,
    speaker: Speaker,
    *,
    on_brain_failure: Callable[[], None] | None = None,
) -> None:
    """The conversation of `chat` and of `run`, with the brain, the notices and the guard.

    `on_brain_failure` is called each time the brain raises an error.
    """
    speaking = threading.Lock()
    with (
        contextlib.closing(create_brain(config)) as brain,
        _announcing_notices(config, brain, speaker, speaking),
    ):
        run_conversation(
            listener,
            brain if on_brain_failure is None else _FailureReportingBrain(brain, on_brain_failure),
            speaker,
            acknowledge_after=config.conversation.acknowledge_after_seconds,
            acknowledgement=f"One moment, {config.character.address}.",
            speaking=speaking,
            opening=SURVEY_REQUEST if needs_survey(config.brain.folder) else None,
            record_utterance=_utterance_recorder(config.brain.folder),
        )


class _FailureReportingBrain:
    """Passes each question on, and reports an error of the brain before raising it again."""

    def __init__(self, brain: Brain, report_failure: Callable[[], None]) -> None:
        self._brain = brain
        self._report_failure = report_failure

    def ask(self, text: str) -> Iterator[str]:
        try:
            yield from self._brain.ask(text)
        except Exception:
            self._report_failure()
            raise


def _utterance_recorder(helper_folder: Path) -> Callable[[str], None]:
    def record(utterance: str) -> None:
        try:
            record_utterance(helper_folder, utterance)
        except OSError:
            # The conversation goes on. Without the record, the guard finds no yes and refuses.
            logger.exception("utterance_not_recorded")

    return record


def _chat_listener_and_speaker(name: str) -> tuple[Listener, Speaker]:
    """The chat screen in a terminal. Plain lines when the input or the output is piped."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        screen = ChatScreen(name)
        return screen, screen
    return LineListener(sys.stdin), PrintSpeaker()


@contextlib.contextmanager
def _announcing_notices(
    config: Config, brain: Brain, speaker: Speaker, speaking: threading.Lock
) -> Iterator[None]:
    """Speak the notices of the brain, the inbox and GitHub during the `with` block."""
    folder = config.brain.folder
    with _watching_github(config.watch) as github_sources:
        sources = [NoticeInbox(folder / INBOX_FOLDER_NAME), *github_sources]
        if isinstance(brain, NoticeSource):
            sources.append(brain)
        joined_source = SeveralSources(sources, folder / NOTICE_LOG_NAME)
        announcer = Announcer(joined_source, speaker, speaking)
        announcer.start()
        try:
            yield
        finally:
            announcer.stop()


@contextlib.contextmanager
def _watching_github(config: WatchConfig) -> Iterator[list[NoticeSource]]:
    """Watch during the `with` block. Without a repository there is nothing to watch."""
    if not config.repositories:
        yield []
        return
    watch = GitHubWatch(config.repositories, config.labels, config.every_seconds)
    watch.start()
    try:
        yield [watch]
    finally:
        watch.stop()


if __name__ == "__main__":
    raise SystemExit(main())

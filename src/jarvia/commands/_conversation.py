"""The conversation that `jarvia chat` and `jarvia run` both hold."""

import contextlib
import logging
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from jarvia.abilities import plugin_folder
from jarvia.announcer import Announcer
from jarvia.character import character_prompt
from jarvia.claude_brain import BrainChoice, ClaudeBrain
from jarvia.claude_router import ClaudeRouter, RouterUnavailable, router_folder
from jarvia.commands._dependencies import BrainFactory
from jarvia.commands._reading import reading_books
from jarvia.commands._start import load_settings
from jarvia.config import (
    EXIT_CONFIG_ERROR,
    Config,
    ConfigError,
    default_config_path,
    old_settings_note,
)
from jarvia.connection import ConnectedBrain, Connection, split_forwarded_line
from jarvia.connection_reflex import ConnectionReflex
from jarvia.connection_wish import ConnectionWishes, has_card
from jarvia.conversation import run_conversation
from jarvia.desk.settings_watch import SettingsWatcher
from jarvia.github_watch import GitHubWatch
from jarvia.guard import settings_with_guard
from jarvia.helper import HelperError, helper_folder, needs_survey
from jarvia.local_sessions import LocalSessionWatch, read_local_sessions
from jarvia.notices import (
    INBOX_FOLDER_NAME,
    NOTICE_LOG_NAME,
    UNFILED_INBOX_FOLDER_NAME,
    NoticeInbox,
    SeveralSources,
    write_notice,
)
from jarvia.one_at_a_time_brain import OneAtATimeBrain
from jarvia.phrases import ACKNOWLEDGEMENTS, varied
from jarvia.ports import Brain, Listener, NoticeSource, Speaker
from jarvia.reflexes import Reflex
from jarvia.refusal_log import STATE_FOLDER_NAME
from jarvia.session_board import BOARD_FOLDER_NAME, Card, cards, clear_board
from jarvia.session_list_refresh import SessionListRefresh
from jarvia.settings._example import example_config
from jarvia.settings.brain import BrainConfig
from jarvia.settings.character import CharacterConfig
from jarvia.settings.conversation import ConversationConfig
from jarvia.settings.library import LibraryConfig
from jarvia.settings.router import RouterConfig
from jarvia.settings.sessions import SessionsConfig
from jarvia.settings.tidy import TidyConfig
from jarvia.settings.waiting import WaitingConfig
from jarvia.settings.watch import WatchConfig
from jarvia.thread_tidying import ThreadTidying, ask_tidy_model
from jarvia.threaded_brain import ThreadedBrain, always_general
from jarvia.threads import (
    GENERAL_THREAD,
    THREADS_FOLDER_NAME,
    UPDATES_THREAD,
    LineAuthor,
    Thread,
    ThreadLine,
    add_line,
    delete_thread,
    lines_of,
    remove_old_threads,
    renamed_title,
    thread_for_text,
    threads,
)
from jarvia.waits import WAITS_FOLDER_NAME, WaitWatch, clear_waits, open_waits, waiting_line

EXIT_HELPER_ERROR = 2
# The lines of a thread that the window of `jarvia run` shows when it is open.
OPEN_THREAD_LINES = 30

# The brain gets this before the owner says anything. It starts the `survey` skill.
SURVEY_REQUEST = "This is the first start on this machine. Run the survey."

ROUTER_UNAVAILABLE_NOTE = (
    "I cannot sort your words while you are connected, so every line goes to the session. "
    "Click Back to Jarvia to come back."
)

logger = logging.getLogger(__name__)


def create_claude_brain(config: Config, session_file: Path | None = None) -> ClaudeBrain:
    brain = config.section(BrainConfig)
    character = config.section(CharacterConfig)
    folder = helper_folder()
    return ClaudeBrain(
        folder,
        brain.command,
        (
            "--settings",
            settings_with_guard(folder),
            "--plugin-dir",
            str(plugin_folder()),
            *brain.extra_args,
        ),
        system_prompt=character_prompt(character.name, character.address),
        session_file=session_file,
        choice=BrainChoice(brain.model, brain.effort),
    )


def create_claude_router(config: Config) -> ClaudeRouter:
    router = config.section(RouterConfig)
    return ClaudeRouter(config.section(BrainConfig).command, router.model, router.timeout_seconds)


class StartFailed(Exception):
    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code


@dataclass(frozen=True)
class ReadyStart:
    config: Config
    # A sentence about the settings file of an older Jarvia, if there is one.
    old_settings_note: str | None
    # The settings file that was loaded. It can be missing, and then every setting is a default.
    config_path: Path


def ready_start(chosen_config_path: Path | None) -> ReadyStart:
    """Make sure that the helper folder exists, and load the settings.

    Raise `StartFailed` with the lines to show the owner, each ending in a line break.
    """
    try:
        config_path = chosen_config_path or default_config_path()
        config = load_settings(config_path)
    except HelperError as error:
        raise StartFailed(f"{error}\n", EXIT_HELPER_ERROR) from error
    except ConfigError as error:
        raise StartFailed(
            f"{error}\nWrite your settings to {config_path}, for example:\n{example_config()}",
            EXIT_CONFIG_ERROR,
        ) from error
    return ReadyStart(config, old_settings_note(config_path), config_path)


def converse(
    config: Config,
    create_brain: BrainFactory,
    listener: Listener,
    speaker: Speaker,
    *,
    on_brain_failure: Callable[[], None] | None = None,
    speaking: "threading.Lock | None" = None,
    connection: Connection | None = None,
    on_note: Callable[[str], None] | None = None,
    session_list_wanted: Callable[[], bool] = lambda: True,
    session_file: Path | None = None,
    config_path: Path | None = None,
    on_model_named: Callable[[str], None] | None = None,
) -> None:
    """The conversation of `chat` and of `run`, with the brain, notices, books and the guard.

    `on_brain_failure` is called each time the brain raises an error.

    Whoever else speaks through `speaker` holds `speaking` while it does.

    With a `connection`, each line goes to the connected session while there is one. With the
    router on, a small model first decides whether a line asks to go back, to connect elsewhere
    or to talk to Jarvia itself. `on_note` gets a note for the owner when the router cannot start.

    Jarvia asks the helper for the sessions of every machine right after the start, and then
    again now and then while `session_list_wanted` says yes.

    With a `session_file`, the helper continues the session that the file names.

    With a `config_path`, a change of `brain.model` or `brain.effort` in that file reaches the
    running brain. `on_model_named` gets the name of the model that really answers.
    """
    folder = helper_folder()
    library_folder = config.section(LibraryConfig).folder
    speaking = threading.Lock() if speaking is None else speaking
    opening = SURVEY_REQUEST if needs_survey(folder) else None
    with (
        contextlib.closing(create_brain(config, session_file)) as created_brain,
        _following_brain_settings(created_brain, config_path, on_model_named),
        reading_books(library_folder, folder, speaker, speaking) as reading,
        _announcing_notices(config, created_brain, reading.speaker, speaking),
        _watching_local_sessions(config, folder / BOARD_FOLDER_NAME),
        _tidying_threads(config, folder / THREADS_FOLDER_NAME),
        _following_connection(config, connection, folder),
        _running_router(config, connection, on_note) as router,
        _refreshing_session_list(
            config, OneAtATimeBrain(created_brain), session_list_wanted, opening
        ) as brain,
    ):
        # Inside the connection, so a line for a connected session is filed as well.
        threaded_brain = _threaded(brain, folder, router, opening)
        connected_brain = (
            threaded_brain if connection is None else ConnectedBrain(threaded_brain, connection)
        )
        reported_brain = (
            connected_brain
            if on_brain_failure is None
            else _FailureReportingBrain(connected_brain, on_brain_failure)
        )
        run_conversation(
            listener,
            reading.interrupting(reported_brain),
            reading.speaker,
            acknowledge_after=config.section(ConversationConfig).acknowledge_after_seconds,
            acknowledgement=lambda: varied(ACKNOWLEDGEMENTS).format(
                address=config.section(CharacterConfig).address
            ),
            speaking=speaking,
            opening=opening,
            # The book commands come first.
            reflexes=(*reading.reflexes, *_connection_reflexes(connection, router)),
        )


@runtime_checkable
class ModelChoosingBrain(Protocol):
    """A brain whose model and effort can change while it runs. `ClaudeBrain` is one."""

    def use_model(self, model: str, effort: str) -> None: ...

    def follow_model_name(self, listener: Callable[[str], None]) -> None: ...


@contextlib.contextmanager
def _following_brain_settings(
    brain: Brain, config_path: Path | None, on_model_named: Callable[[str], None] | None
) -> Iterator[None]:
    """Hand each change of the model or the effort in the file to the brain, in the block."""
    if not isinstance(brain, ModelChoosingBrain):
        yield
        return
    if on_model_named is not None:
        brain.follow_model_name(on_model_named)
    if config_path is None:
        yield
        return

    def use_brain_settings(new_config: Config) -> None:
        brain_settings = new_config.section(BrainConfig)
        brain.use_model(brain_settings.model, brain_settings.effort)

    def log_settings_problem(problem: str) -> None:
        # The headset tells the owner about a broken file, and the brain keeps its choice.
        logger.warning("brain_settings_not_loaded: %s", problem)

    watcher = SettingsWatcher(config_path, use_brain_settings, log_settings_problem)
    watcher.start()
    try:
        yield
    finally:
        watcher.stop()


@contextlib.contextmanager
def _watching_local_sessions(config: Config, board_folder: Path) -> Iterator[None]:
    """Put the sessions of this machine on the board every few seconds, in the `with` block."""
    every_seconds = config.section(SessionsConfig).local_every_seconds
    if every_seconds == 0:
        yield
        return
    command = config.section(BrainConfig).command
    # Jarvia's own `claude` processes run there, and they are no sessions of the owner.
    watch = LocalSessionWatch(
        lambda: read_local_sessions(command),
        board_folder,
        every_seconds,
        own_folders=(helper_folder(), router_folder()),
    )
    watch.start()
    try:
        yield
    finally:
        watch.stop()


@contextlib.contextmanager
def _tidying_threads(config: Config, threads_folder: Path) -> Iterator[None]:
    """Let a model tidy the threads now and then, in the `with` block, when `[tidy]` is on."""
    tidy = config.section(TidyConfig)
    if not tidy.enabled:
        yield
        return
    command = config.section(BrainConfig).command
    tidying = ThreadTidying(
        threads_folder,
        lambda question: ask_tidy_model(command, tidy.model, tidy.timeout_seconds, question),
        tidy.every_minutes * 60,
    )
    tidying.start()
    try:
        yield
    finally:
        tidying.stop()


@contextlib.contextmanager
def _refreshing_session_list(
    config: Config,
    brain: OneAtATimeBrain,
    session_list_wanted: Callable[[], bool],
    opening: str | None,
) -> Iterator[OneAtATimeBrain]:
    """Ask the helper for the sessions of every machine now and then, in the `with` block.

    The conversation asks its questions through the brain this yields, so the two never ask
    at once.
    """
    every_minutes = config.section(SessionsConfig).helper_every_minutes
    if every_minutes == 0:
        yield brain
        return
    refresh = SessionListRefresh(
        brain, every_minutes * 60, session_list_wanted, after_opening=opening is not None
    )
    refresh.start()
    try:
        yield brain
    finally:
        refresh.stop()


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


@contextlib.contextmanager
def _following_connection(
    config: Config, connection: Connection | None, folder: Path
) -> Iterator[None]:
    """Take the helper's wishes, and tell the owner each change, during the `with` block."""
    if connection is None:
        yield
        return
    announcer = ConnectionAnnouncer(folder, config.section(CharacterConfig).address)
    connection.on_changed(announcer.announce)
    # The window may have connected while the brain started.
    announcer.start_from(connection.connected_to)
    wishes = ConnectionWishes(folder, connection)
    wishes.start()
    try:
        yield
    finally:
        wishes.stop()
        announcer.stop()


@contextlib.contextmanager
def _running_router(
    config: Config, connection: Connection | None, on_note: Callable[[str], None] | None
) -> Iterator[ClaudeRouter | None]:
    """The router, running during the `with` block. None when it is off or did not start.

    `on_note` hears that it did not start only with a connection, which then loses its sorting.
    """
    if not config.section(RouterConfig).enabled:
        yield None
        return
    router = create_claude_router(config)
    try:
        router.start()
    except RouterUnavailable:
        logger.exception("router_not_started")
        if connection is not None and on_note is not None:
            on_note(ROUTER_UNAVAILABLE_NOTE)
        yield None
        return
    try:
        yield router
    finally:
        router.close()


def _connection_reflexes(
    connection: Connection | None, router: ClaudeRouter | None
) -> tuple[Reflex, ...]:
    """The reflex that lets the router sort each line while connected, if both are there."""
    if connection is None or router is None:
        return ()
    return (ConnectionReflex(connection, router, _current_session_names),)


def _threaded(
    brain: Brain, folder: Path, router: ClaudeRouter | None, opening: str | None
) -> ThreadedBrain:
    """The brain that files the talk in threads. Without a router, each line goes to general."""
    return ThreadedBrain(
        brain,
        folder / THREADS_FOLDER_NAME,
        always_general if router is None else router.choose_thread,
        split_forwarded_line,
        # The owner did not say the opening.
        unfiled_requests=() if opening is None else (opening,),
    )


def _current_session_names() -> list[str]:
    return [card.session_name for card in current_session_cards()]


# Of several changes within this many seconds, Jarvia says only the last one.
SETTLE_SECONDS = 1.5


class Cancellable(Protocol):
    def cancel(self) -> None: ...


def start_daemon_timer(seconds: float, action: Callable[[], None]) -> Cancellable:
    timer = threading.Timer(seconds, action)
    timer.daemon = True
    timer.start()
    return timer


class ConnectionAnnouncer:
    """Puts the sentence for each change of the connection into the inbox, for Jarvia to say.

    Example:
        connection.on_changed(ConnectionAnnouncer(helper_folder(), "sir").announce)
    """

    def __init__(
        self,
        helper_folder: Path,
        address: str,
        start_timer: Callable[[float, Callable[[], None]], Cancellable] = start_daemon_timer,
    ) -> None:
        self._helper_folder = helper_folder
        self._address = address
        self._start_timer = start_timer
        # `announce` runs in the thread that changed the connection, `announce_settled` in the
        # thread of the timer.
        self._lock = threading.Lock()
        self._connected_to: str | None = None
        self._last_said_session: str | None = None
        self._left_session: str | None = None
        self._waiting_timer: Cancellable | None = None

    def start_from(self, session_name: str | None) -> None:
        """Know the session connected before this announcer was told, without a sentence."""
        with self._lock:
            self._connected_to = session_name
            self._last_said_session = session_name

    def announce(self, session_name: str | None, said_by_owner_in_window: bool = False) -> None:
        """Note the change, and say it once the connection has not changed for a while.

        A change that the owner made in the window is not said: the window shows it.
        """
        with self._lock:
            if session_name is None:
                self._left_session = self._connected_to
            self._connected_to = session_name
            if self._waiting_timer is not None:
                self._waiting_timer.cancel()
            self._waiting_timer = None
            if said_by_owner_in_window:
                self._last_said_session = session_name
                return
            self._waiting_timer = self._start_timer(SETTLE_SECONDS, self.announce_settled)

    def announce_settled(self) -> None:
        with self._lock:
            self._waiting_timer = None
            if self._connected_to == self._last_said_session:
                return
            self._last_said_session = self._connected_to
            connected_to = self._connected_to
            left_session = self._left_session
        try:
            # The unfiled inbox, because the sentence is no line of any thread.
            write_notice(
                self._helper_folder / UNFILED_INBOX_FOLDER_NAME,
                self._sentence(connected_to, left_session),
            )
        except OSError:
            # The window still shows the change.
            logger.exception("connection_notice_not_written")

    def stop(self) -> None:
        with self._lock:
            if self._waiting_timer is not None:
                self._waiting_timer.cancel()
            self._waiting_timer = None

    def _sentence(self, connected_to: str | None, left_session: str | None) -> str:
        if connected_to is not None:
            return f"Connected to {spoken_session_name(connected_to)}, {self._address}."
        board_folder = self._helper_folder / BOARD_FOLDER_NAME
        if left_session is not None and not has_card(board_folder, left_session):
            return f"{left_session} is gone. Back with me, {self._address}."
        return f"Back with me, {self._address}."


def spoken_session_name(session_name: str) -> str:
    """The session name as the mouth says it, without "underscore"."""
    return session_name.replace("_", " ").strip()


@contextlib.contextmanager
def _announcing_notices(
    config: Config, brain: Brain, speaker: Speaker, speaking: threading.Lock
) -> Iterator[None]:
    """Speak the notices of the brain, the inbox, the waits and GitHub during the `with` block."""
    folder = helper_folder()
    waits_folder = folder / WAITS_FOLDER_NAME
    # A new helper session expects no reply that an earlier one waited for.
    clear_waits(waits_folder)
    # A new helper session knows nothing of the old board.
    clear_board(folder / BOARD_FOLDER_NAME)
    # The threads are the memory across starts, so only the old ones go.
    remove_old_threads(folder / THREADS_FOLDER_NAME)
    waiting = config.section(WaitingConfig)
    wait_watch = WaitWatch(waits_folder, waiting.update_every_seconds, waiting.ask_after_seconds)
    watch_config = config.section(WatchConfig)
    with _watching_github(watch_config, folder / STATE_FOLDER_NAME) as github_sources:
        inbox = NoticeInbox(folder / INBOX_FOLDER_NAME)
        unfiled_inbox = NoticeInbox(folder / UNFILED_INBOX_FOLDER_NAME)
        sources = [inbox, unfiled_inbox, wait_watch, *github_sources]
        if isinstance(brain, NoticeSource):
            sources.append(brain)
        recorder = NoticeRecorder(folder, inbox, github_sources, unfiled_inbox)
        joined_source = SeveralSources(sources, folder / NOTICE_LOG_NAME, recorder.record)
        announcer = Announcer(joined_source, speaker, speaking)
        announcer.start()
        try:
            yield
        finally:
            announcer.stop()


class NoticeRecorder:
    """Files each spoken notice in the thread it belongs to.

    A notice of GitHub goes to the updates. A notice of the inbox goes to the session it names,
    or else to the updates. Any other notice goes to the session it names, or else to general.
    A notice of the unfiled inbox goes to no thread.

    Example:
        recorder = NoticeRecorder(helper_folder(), inbox, [github_watch], unfiled_inbox)
        SeveralSources(sources, log_path, recorder.record)
    """

    def __init__(
        self,
        helper_folder: Path,
        inbox: NoticeSource,
        github_sources: Sequence[NoticeSource],
        unfiled_inbox: NoticeSource | None = None,
    ) -> None:
        self._helper_folder = helper_folder
        self._inbox = inbox
        self._github_sources = list(github_sources)
        self._unfiled_inbox = unfiled_inbox

    def record(self, source: NoticeSource, notice: str) -> None:
        if source is self._unfiled_inbox:
            return
        add_line(
            self._helper_folder / THREADS_FOLDER_NAME,
            self._thread_title(source, notice),
            LineAuthor.NOTICE,
            notice,
        )

    def _thread_title(self, source: NoticeSource, notice: str) -> str:
        if source in self._github_sources:
            return UPDATES_THREAD
        fallback = UPDATES_THREAD if source is self._inbox else GENERAL_THREAD
        session_names = [
            card.session_name for card in cards(self._helper_folder / BOARD_FOLDER_NAME)
        ]
        return thread_for_text(notice, session_names, fallback)


def current_waiting_lines() -> list[str]:
    """The lines on the screen for the waits that run now, the oldest first."""
    try:
        waits = open_waits(helper_folder() / WAITS_FOLDER_NAME)
    except OSError:
        # The screen goes on without the lines. The spoken updates report the problem.
        return []
    now = time.time()
    return [waiting_line(wait, now) for wait in waits]


def current_session_cards() -> list[Card]:
    """The cards of the board now, for the left column of the window."""
    try:
        return cards(helper_folder() / BOARD_FOLDER_NAME)
    except OSError:
        # The window goes on without the cards.
        logger.exception("board_not_readable")
        return []


def current_thread_list() -> list[Thread]:
    """The threads now, the newest first, for the right column of the window."""
    try:
        return threads(helper_folder() / THREADS_FOLDER_NAME)
    except OSError:
        # The window goes on without the threads.
        logger.exception("threads_not_readable")
        return []


def current_thread_lines(title: str) -> list[ThreadLine]:
    """The last lines of one thread, the oldest first, for the right column of the window."""
    try:
        return lines_of(helper_folder() / THREADS_FOLDER_NAME, title, OPEN_THREAD_LINES)
    except OSError:
        logger.exception("threads_not_readable")
        return []


def current_renamed_thread(title: str) -> str | None:
    """The title that a thread has now after the tidy pass renamed it, or None."""
    try:
        return renamed_title(helper_folder() / THREADS_FOLDER_NAME, title)
    except OSError:
        logger.exception("threads_not_readable")
        return None


def delete_helper_thread(title: str) -> None:
    """Remove one thread of the helper for good, when the owner deletes it in the window."""
    try:
        delete_thread(helper_folder() / THREADS_FOLDER_NAME, title)
    except OSError:
        # The window goes on, and the row stays.
        logger.exception("thread_not_deletable")


@contextlib.contextmanager
def _watching_github(config: WatchConfig, state_folder: Path) -> Iterator[list[NoticeSource]]:
    """Watch during the `with` block. Without a repository there is nothing to watch."""
    if not config.repositories:
        yield []
        return
    watch = GitHubWatch(config.repositories, config.labels, config.every_seconds, state_folder)
    watch.start()
    try:
        yield [watch]
    finally:
        watch.stop()

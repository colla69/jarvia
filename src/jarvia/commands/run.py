"""`jarvia run`: the conversation in the background, with a tray icon and a text window."""

import argparse
import logging
import sys
import threading
from pathlib import Path
from typing import Protocol

from jarvia.brain_settings import BrainSettingsFile
from jarvia.claude_router import router_folder
from jarvia.commands import EXIT_OK
from jarvia.commands._conversation import (
    StartFailed,
    converse,
    current_renamed_thread,
    current_session_cards,
    current_thread_lines,
    current_thread_list,
    current_waiting_lines,
    delete_helper_thread,
    ready_start,
)
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.commands._self_update import updating_by_itself
from jarvia.config import Config
from jarvia.connection import Connection
from jarvia.heard_log import HeardLog
from jarvia.helper import helper_folder
from jarvia.local_sessions import read_running_sessions
from jarvia.notices import INBOX_FOLDER_NAME
from jarvia.phrases import varied
from jarvia.ports import Listener, Speaker
from jarvia.refusal_log import STATE_FOLDER_NAME
from jarvia.screen_stop import refuse_when_stopped
from jarvia.session_board import BOARD_FOLDER_NAME, remove_card
from jarvia.session_ending import EndResult, end_session
from jarvia.session_text import SessionTextWatch, claude_folder, find_session_file
from jarvia.sessions import same_name
from jarvia.settings.brain import BrainConfig
from jarvia.settings.character import CharacterConfig
from jarvia.settings.update import UpdateConfig
from jarvia.settings.voice import VoiceConfig
from jarvia.start_line import BACK_LINES
from jarvia.terminal_typing import SessionTyping, can_type_on_this_system, terminals_of_this_system
from jarvia.threads import THREADS_FOLDER_NAME, delete_thread, session_thread_title
from jarvia.update.layout import installed_layout, running_version
from jarvia.update.switch import mark_healthy, report_rollback
from jarvia.update.watcher import ActivityListener, OwnerActivity, SystemClock, report_news

ALREADY_RUNNING_LINE = "Jarvia is already running."
COULD_NOT_STOP_NOTE = "I could not stop {name}, so I left it on the list."
NOT_ON_THIS_MACHINE_NOTE = (
    "{name} does not run on this machine, so I could not stop it. It may come back on the list."
)
HELPER_SESSION_FILE_NAME = "helper-session"

logger = logging.getLogger(__name__)


class DeskWindow(Listener, Speaker, Protocol):
    """The window of `jarvia run`, as the conversation sees it."""

    def report_brain_failure(self) -> None: ...

    def report_note(self, text: str) -> None: ...

    def report_answering_model(self, model_name: str) -> None: ...

    # The name comes from Qt. Reading it from another thread only reads a flag of the window.
    def isVisible(self) -> bool: ...


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser(
        "run", help="run in the background, with a tray icon and a text window"
    )
    add_config_option(parser)


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    # Qt loads only here, so `chat` still works on a machine where Qt cannot load.
    from jarvia.desk.app import run_desk, show_running_jarvia, show_start_error
    from jarvia.desk.screenshots import SCREENSHOTS_FOLDER_NAME, remove_old_screenshots

    if show_running_jarvia():
        print(ALREADY_RUNNING_LINE)
        return EXIT_OK

    screenshots_folder = helper_folder() / STATE_FOLDER_NAME / SCREENSHOTS_FOLDER_NAME
    try:
        remove_old_screenshots(screenshots_folder)
    except OSError:
        # Old pictures only take space, and Jarvia must start.
        logger.exception("old_screenshots_not_removed")

    try:
        start = ready_start(arguments.config)
    except StartFailed as failure:
        print(failure.message, end="", file=sys.stderr)
        show_start_error(failure.message)
        return failure.exit_code
    config = start.config
    # Made anew at each start, so a connection never survives a restart.
    connection = Connection()

    def converse_in(window: DeskWindow) -> None:
        activity = OwnerActivity(SystemClock())
        speaking = threading.Lock()
        ears_and_mouth = ears_and_mouth_of(config, start.config_path, window)
        with updating_by_itself(config.section(UpdateConfig), ears_and_mouth, speaking, activity):
            converse(
                config,
                dependencies.create_brain,
                ActivityListener(ears_and_mouth, activity),
                ears_and_mouth,
                on_brain_failure=window.report_brain_failure,
                speaking=speaking,
                connection=connection,
                on_note=window.report_note,
                # Asking the helper costs a turn, so only an open window gets a fresh list.
                session_list_wanted=window.isVisible,
                # Only `run` continues, as `chat` can run beside it, and a session must never
                # be open in two places.
                session_file=helper_folder() / STATE_FOLDER_NAME / HELPER_SESSION_FILE_NAME,
                config_path=start.config_path,
                on_model_named=window.report_answering_model,
            )

    return run_desk(
        config.section(CharacterConfig).name,
        helper_folder(),
        converse_in,
        start_note=start.old_settings_note,
        on_ready=_report_healthy_start,
        waiting_lines=current_waiting_lines,
        session_cards=current_session_cards,
        thread_list=current_thread_list,
        thread_lines=current_thread_lines,
        delete_thread=delete_helper_thread,
        renamed_thread=current_renamed_thread,
        delete_session=lambda session_name: delete_owner_session(
            session_name, config.section(BrainConfig).command
        ),
        connection=connection,
        screenshots_folder=screenshots_folder,
        session_text=SessionTextWatch(
            lambda session_name: session_file_of(session_name, config.section(BrainConfig).command)
        ),
        brain_settings=BrainSettingsFile(start.config_path),
        session_models=terminal_session_models(config.section(BrainConfig).command),
    )


def terminal_session_models(command: str) -> SessionTyping | None:
    """What lets the menus type into a session in a terminal, or None on another system.

    `command` is the `claude` command of the `[brain]` settings.
    """
    if not can_type_on_this_system():
        return None
    return SessionTyping(
        lambda: read_running_sessions(command), terminals_of_this_system(), refuse_when_stopped
    )


def session_file_of(session_name: str, command: str) -> Path | None:
    """The session file of the one session of this machine with this name, or None.

    `command` is the `claude` command of the `[brain]` settings.
    """
    sessions = read_running_sessions(command)
    if sessions is None:
        return None
    named = [session for session in sessions if same_name(session.name, session_name)]
    if len(named) != 1 or named[0].session_id is None:
        return None
    return find_session_file(named[0].session_id, claude_folder())


def delete_owner_session(session_name: str, command: str) -> str:
    """Stop a session of this machine, then take its card and its thread away.

    Give the note for the window, or an empty text. A session that could not be stopped keeps
    its card and its thread. `command` is the `claude` command of the `[brain]` settings.
    """
    # Jarvia's own `claude` processes run there, and the owner must not stop them.
    result = end_session(session_name, command, own_folders=(helper_folder(), router_folder()))
    if result == EndResult.COULD_NOT_STOP:
        return COULD_NOT_STOP_NOTE.format(name=session_name)
    try:
        remove_card(helper_folder() / BOARD_FOLDER_NAME, session_name)
        delete_thread(helper_folder() / THREADS_FOLDER_NAME, session_thread_title(session_name))
    except OSError:
        # The session is stopped. The card goes when the board next changes.
        logger.exception("session_card_not_removed")
    if result == EndResult.NOT_ON_THIS_MACHINE:
        return NOT_ON_THIS_MACHINE_NOTE.format(name=session_name)
    return ""


def ears_and_mouth_of(config: Config, config_path: Path, window: DeskWindow) -> DeskWindow:
    """The window, and with the voice on, also the microphone and the mouth.

    The voice follows changes of `config_path` while it runs.
    """
    if not config.section(VoiceConfig).enabled:
        window.say(varied(BACK_LINES))
        return window
    # Not at the top of the file: without the voice, no sound library may load.
    from jarvia.desk.headset import start_headset

    heard_log = HeardLog(helper_folder())
    return start_headset(config, config_path, window, heard_log, start_line=varied(BACK_LINES))


def _report_healthy_start() -> None:
    """Tell the launcher that this version starts. Outside the installed copy, do nothing."""
    layout = installed_layout()
    version = running_version(layout)
    if version is None:
        return
    try:
        mark_healthy(layout, version)
        report_rollback(layout, helper_folder())
        report_news(layout.news, version, helper_folder() / INBOX_FOLDER_NAME)
    except OSError:
        # Jarvia itself works, and it must go on.
        logger.exception("start_not_reported")

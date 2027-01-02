"""`jarvia run`: one Qt application with a tray icon, a hidden window and a worker thread."""

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from jarvia.atspi_worker import JARVIA_PROGRAM_NAME
from jarvia.connection import Connection
from jarvia.desk.brain_menus import BrainSettings, SessionModels
from jarvia.desk.single_instance import ShowRequests, ask_running_jarvia_to_show, instance_name
from jarvia.desk.tray import DeskTray
from jarvia.desk.window import ConversationWindow, SessionTextSource
from jarvia.session_board import Card
from jarvia.threads import Thread, ThreadLine

EXIT_OK = 0
# An answer that is under way when the owner quits gets this long to end.
CONVERSATION_END_TIMEOUT_SECONDS = 10
NO_TRAY_NOTE = "There is no system tray here, so this window stays open. Closing it ends Jarvia."
CONVERSATION_FAILURE_NOTE = "The brain could not be started or died. Quit, and look at the log."

logger = logging.getLogger(__name__)


def run_desk(
    name: str,
    helper_folder: Path,
    converse: Callable[[ConversationWindow], None],
    *,
    start_note: str | None = None,
    on_ready: Callable[[], None] = lambda: None,
    waiting_lines: Callable[[], list[str]] | None = None,
    session_cards: Callable[[], list[Card]] | None = None,
    thread_list: Callable[[], list[Thread]] | None = None,
    thread_lines: Callable[[str], list[ThreadLine]] | None = None,
    delete_thread: Callable[[str], None] = lambda title: None,
    renamed_thread: Callable[[str], str | None] = lambda title: None,
    delete_session: Callable[[str], str] = lambda session_name: "",
    connection: Connection | None = None,
    screenshots_folder: Path | None = None,
    session_text: SessionTextSource | None = None,
    brain_settings: BrainSettings | None = None,
    session_models: SessionModels | None = None,
) -> int:
    """Run `converse` in a worker thread, with the window as its listener and speaker.

    The window shows `start_note` from the beginning, and the lines of `waiting_lines` above
    the input line. It shows the cards of `session_cards` on the left, and the threads of
    `thread_list` and `thread_lines` on the right, and `delete_thread` removes a thread that the
    owner deletes, and `renamed_thread` gives the title that a renamed thread has now.
    `delete_session` stops a session whose card the owner deletes, giving a note or an empty
    text. It connects the owner to a session through `connection`. It keeps pasted screenshots
    in `screenshots_folder`. While connected, it shows the text of the session from
    `session_text`. With `brain_settings`, the window shows the menus for the model and the
    effort of the helper, and with `session_models`, they change a connected session in a
    terminal of this machine. `on_ready` is called once, when the tray icon or the
    window is up. Return when the owner chooses Quit, after the conversation has ended.
    """
    application = _application()
    application.setQuitOnLastWindowClosed(False)
    has_tray = QSystemTrayIcon.isSystemTrayAvailable()
    window = ConversationWindow(
        name,
        closing_quits=not has_tray,
        waiting_lines=waiting_lines,
        session_cards=session_cards,
        thread_list=thread_list,
        thread_lines=thread_lines,
        delete_thread=delete_thread,
        renamed_thread=renamed_thread,
        delete_session=delete_session,
        connection=connection,
        screenshots_folder=screenshots_folder,
        session_text=session_text,
        brain_settings=brain_settings,
        session_models=session_models,
    )
    window.quit_requested.connect(application.quit)
    tray = _tray(name, window, helper_folder, application) if has_tray else None
    notes = [note for note in (start_note, None if has_tray else NO_TRAY_NOTE) if note]
    if notes:
        window.show_note("\n".join(notes))
        # Behind a tray icon the window is hidden, and nobody would see the note.
        window.open()

    show_requests = ShowRequests(instance_name(), window.open)

    worker = threading.Thread(
        target=_converse_in_worker, args=(converse, window), name="conversation", daemon=True
    )
    worker.start()
    # The first thing that the running application does.
    QTimer.singleShot(0, on_ready)
    application.exec()

    show_requests.close()
    window.end_conversation()
    worker.join(CONVERSATION_END_TIMEOUT_SECONDS)
    if worker.is_alive():
        # Only the worker closes the brain, so a `claude` process can be left behind.
        logger.warning("conversation_did_not_end_in_time")
    if tray is not None:
        tray.hide()
    return EXIT_OK


def show_running_jarvia() -> bool:
    """Ask the Jarvia of this user to show its window. Return False when none runs."""
    # A Qt socket without an application prints warnings. `run_desk` reuses this one.
    _application()
    return ask_running_jarvia_to_show(instance_name())


def show_start_error(message: str) -> None:
    _application()
    QMessageBox.critical(None, "Jarvia", message)


def _application() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    application = QApplication([])
    # `jarvia app` leaves out the program with this name, so the helper never presses Jarvia.
    application.setApplicationName(JARVIA_PROGRAM_NAME)
    return application


def _tray(
    name: str, window: ConversationWindow, helper_folder: Path, application: QApplication
) -> DeskTray:
    def ask(question: str) -> None:
        window.open()
        window.send(question)

    tray = DeskTray(
        name,
        toggle_window=window.toggle,
        open_window=window.open,
        ask=ask,
        open_helper_folder=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(helper_folder)),
        quit_jarvia=application.quit,
    )
    window.state_changed.connect(tray.show_state)
    window.said_while_hidden.connect(tray.notify)
    return tray


def _converse_in_worker(
    converse: Callable[[ConversationWindow], None], window: ConversationWindow
) -> None:
    try:
        converse(window)
    except Exception:
        logger.exception("conversation_failed")
        window.report_conversation_failure(CONVERSATION_FAILURE_NOTE)

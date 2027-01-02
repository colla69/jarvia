"""Two small menus in the top bar: the model and the effort of the helper."""

import threading
from collections.abc import Callable, Sequence
from typing import Protocol

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QWidget

from jarvia.claude_brain import BrainChoice
from jarvia.screen_control import ScreenError
from jarvia.session_text import SessionTextLine
from jarvia.settings.brain import EFFORT_LEVELS, MODEL_ALIASES
from jarvia.terminal_typing import TypingRefused

DEFAULT_ENTRY = "Default"
UNKNOWN_ENTRY = "?"
MODEL_TIP = "The model of the helper"
ANSWERING_MODEL_TIP = "The model of the helper. Answering now: {name}"
EFFORT_TIP = "How hard the helper thinks"
SESSION_MODEL_TIP = (
    "The model of {name}, from its newest answer. Jarvia cannot change it. Change it in that "
    "session: with /model in its terminal, or in the model menu of the Claude app."
)
SESSION_EFFORT_TIP = (
    "Jarvia cannot see or change how hard {name} thinks. Change it in that session: with "
    "/effort in its terminal, or in the Claude app."
)
TERMINAL_MODEL_TIP = (
    "The model of {name}, from its newest answer. A choice types /model into its terminal. "
    "A model with … is typed and waits for the next answer."
)
TERMINAL_EFFORT_TIP = (
    "How hard {name} thinks. Its conversation does not say it, so a value with … is only "
    "what Jarvia typed. A choice types /effort into its terminal."
)
# Shown behind a value that Jarvia typed and that no answer has confirmed yet.
NOT_CONFIRMED_MARK = " …"
# The voice can change the settings too, and the menus must show it soon.
REFRESH_MILLISECONDS = 2000


class BrainSettings(Protocol):
    """The settings file, as the menus see it. `BrainSettingsFile` is one."""

    def current_choice(self) -> BrainChoice: ...

    def choose_model(self, model: str) -> str:
        """Write the model, and give a note for the owner when it failed, or ""."""
        ...

    def choose_effort(self, effort: str) -> str:
        """Write the effort, and give a note for the owner when it failed, or ""."""
        ...


class SessionModels(Protocol):
    """The sessions in a terminal of this machine. `SessionTyping` is one.

    Both methods can take seconds, so the menus call them in a thread of their own.
    """

    def runs_in_terminal(self, session_name: str) -> bool: ...

    def change(self, session_name: str, choice: BrainChoice) -> str:
        """Type the choice into the session, and give the line for the owner.

        Raises `TypingRefused` or `ScreenError` when it typed nothing.
        """
        ...


class BrainMenus(QWidget):
    """Shows the choice in the settings, and writes a new choice there.

    A running brain follows the settings file, so the menus never talk to the brain. The
    first entry of each menu is `Default`. The menu of the models also lists the value in the
    settings when it is not one of the aliases.

    While the owner is connected to another session, the menus show that session instead.
    With `session_models`, a session in a terminal of this machine can be changed: a choice
    types `/model` or `/effort` into it. Every other session shows greyed out.

    Example:
        menus = BrainMenus(BrainSettingsFile(config_path), window.show_note, session_models)
        menus.report_answering_model("claude-sonnet-5-5")  # from any thread
        menus.show_session("alpha", newest_answer_of(lines))
        menus.show_helper()
    """

    _model_named = Signal(str)
    # The session name, and whether it runs in a terminal.
    _terminal_checked = Signal(str, bool)
    # The session name, the choice that was typed or None when nothing was, and the line for
    # the owner.
    _typing_ended = Signal(str, object, str)

    def __init__(
        self,
        settings: BrainSettings,
        report_note: Callable[[str], None],
        session_models: SessionModels | None = None,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._report_note = report_note
        self._session_models = session_models
        self._helper_model_tip = MODEL_TIP
        # The name of the connected session that the menus show, or None for the helper.
        self._shown_session: str | None = None
        self._session = _ShownSession()
        # Kept apart from `_session`, which is new after the owner leaves and comes back: a
        # second typing into the same tab must wait for the first to end.
        self._sessions_being_typed: set[str] = set()
        self._model_menu = _menu("modelMenu", MODEL_TIP)
        self._effort_menu = _menu("effortMenu", EFFORT_TIP)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._model_menu)
        layout.addWidget(self._effort_menu)
        self._model_menu.activated.connect(self._choose_model)
        self._effort_menu.activated.connect(self._choose_effort)
        self._model_named.connect(self._show_answering_model)
        self._terminal_checked.connect(self._show_terminal_check)
        self._typing_ended.connect(self._show_typing_result)
        self._model_menu.installEventFilter(self)
        self._effort_menu.installEventFilter(self)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(REFRESH_MILLISECONDS)
        self.refresh()

    @property
    def model_menu(self) -> QComboBox:
        return self._model_menu

    @property
    def effort_menu(self) -> QComboBox:
        return self._effort_menu

    def refresh(self) -> None:
        """Show the choice that the settings file holds now, unless a session is shown."""
        if self._shown_session is not None:
            return
        choice = self._settings.current_choice()
        _show_entries(self._model_menu, _model_values(choice.model), choice.model)
        _show_entries(self._effort_menu, ("", *EFFORT_LEVELS), choice.effort)

    def report_answering_model(self, model_name: str) -> None:
        """Show the name of the model that really answers. Can be called from any thread."""
        self._model_named.emit(model_name)

    def show_session(self, session_name: str, newest_answer: SessionTextLine | None) -> None:
        """Show the model of a connected session from its newest answer, or `?` without one.

        The effort of another session is not in its conversation, so it shows `?`, or what
        Jarvia typed.
        """
        if session_name != self._shown_session:
            self._shown_session = session_name
            self._session = _ShownSession()
            self._check_terminal_of(session_name)
        self._session.see_answer(newest_answer)
        self._show_the_session()

    def show_helper(self) -> None:
        """Show the choice of the helper again, and let the owner change it."""
        if self._shown_session is None:
            return
        self._shown_session = None
        self._session = _ShownSession()
        self._model_menu.setEnabled(True)
        self._effort_menu.setEnabled(True)
        self._model_menu.setToolTip(self._helper_model_tip)
        self._effort_menu.setToolTip(EFFORT_TIP)
        self.refresh()

    def _choose_model(self, index: int) -> None:
        model = self._model_menu.itemData(index)
        if self._shown_session is None:
            self._show_note_of(self._settings.choose_model(model))
        elif model is not None:
            self._type_into_session(BrainChoice(model, ""))

    def _choose_effort(self, index: int) -> None:
        effort = self._effort_menu.itemData(index)
        if self._shown_session is None:
            self._show_note_of(self._settings.choose_effort(effort))
        elif effort is not None:
            self._type_into_session(BrainChoice("", effort))

    def _show_note_of(self, note: str) -> None:
        if note:
            self._report_note(note)
        self.refresh()

    def _show_answering_model(self, model_name: str) -> None:
        self._helper_model_tip = ANSWERING_MODEL_TIP.format(name=model_name)
        if self._shown_session is None:
            self._model_menu.setToolTip(self._helper_model_tip)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Drop the mouse wheel over a menu of a session: one stray turn would type into it."""
        if event.type() == QEvent.Type.Wheel and self._shown_session is not None:
            return True
        return super().eventFilter(watched, event)

    def _check_terminal_of(self, session_name: str) -> None:
        session_models = self._session_models
        if session_models is None:
            return

        def check() -> None:
            self._terminal_checked.emit(session_name, session_models.runs_in_terminal(session_name))

        threading.Thread(target=check, name="session-terminal-check", daemon=True).start()

    def _show_terminal_check(self, session_name: str, runs_in_terminal: bool) -> None:
        if session_name != self._shown_session:
            # The owner went back or on to another session before the check ended.
            return
        self._session.runs_in_terminal = runs_in_terminal
        self._show_the_session()

    def _type_into_session(self, choice: BrainChoice) -> None:
        session_name = self._shown_session
        session_models = self._session_models
        if session_name is None or session_models is None:
            return
        if session_name in self._sessions_being_typed:
            return
        self._sessions_being_typed.add(session_name)
        self._show_the_session()

        def type_choice() -> None:
            try:
                line = session_models.change(session_name, choice)
            except (TypingRefused, ScreenError) as refusal:
                self._typing_ended.emit(session_name, None, str(refusal))
                return
            self._typing_ended.emit(session_name, choice, line)

        threading.Thread(target=type_choice, name="session-typing", daemon=True).start()

    def _show_typing_result(
        self, session_name: str, typed_choice: BrainChoice | None, line: str
    ) -> None:
        self._report_note(line)
        self._sessions_being_typed.discard(session_name)
        if session_name != self._shown_session:
            return
        if typed_choice is not None:
            self._session.remember_typed(typed_choice)
        self._show_the_session()

    def _show_the_session(self) -> None:
        session_name = self._shown_session
        if session_name is None:
            return
        session = self._session
        if not session.runs_in_terminal:
            _show_one_entry(
                self._model_menu, session.model_text(), SESSION_MODEL_TIP.format(name=session_name)
            )
            _show_one_entry(
                self._effort_menu, UNKNOWN_ENTRY, SESSION_EFFORT_TIP.format(name=session_name)
            )
            return
        _show_session_entries(
            self._model_menu,
            session.model_text(),
            MODEL_ALIASES,
            TERMINAL_MODEL_TIP.format(name=session_name),
        )
        _show_session_entries(
            self._effort_menu,
            session.effort_text(),
            EFFORT_LEVELS,
            TERMINAL_EFFORT_TIP.format(name=session_name),
        )
        # While Jarvia types, a second choice must wait.
        is_typing = session_name in self._sessions_being_typed
        self._model_menu.setEnabled(not is_typing)
        self._effort_menu.setEnabled(not is_typing)


class _ShownSession:
    """What the menus know of the connected session."""

    def __init__(self) -> None:
        self.runs_in_terminal = False
        self._newest_answer: SessionTextLine | None = None
        # The model that Jarvia typed, until an answer newer than `_answer_before_typing`.
        self._typed_model = ""
        self._answer_before_typing: SessionTextLine | None = None
        # No answer names the effort, so a typed effort is never confirmed.
        self._typed_effort = ""

    def see_answer(self, newest_answer: SessionTextLine | None) -> None:
        self._newest_answer = newest_answer
        if newest_answer != self._answer_before_typing:
            self._typed_model = ""

    def remember_typed(self, choice: BrainChoice) -> None:
        if choice.model:
            self._typed_model = choice.model
            self._answer_before_typing = self._newest_answer
        if choice.effort:
            self._typed_effort = choice.effort

    def model_text(self) -> str:
        if self._typed_model:
            return self._typed_model + NOT_CONFIRMED_MARK
        if self._newest_answer is not None and self._newest_answer.model:
            return self._newest_answer.model
        return UNKNOWN_ENTRY

    def effort_text(self) -> str:
        return self._typed_effort + NOT_CONFIRMED_MARK if self._typed_effort else UNKNOWN_ENTRY


def _model_values(current_model: str) -> tuple[str, ...]:
    values = ("", *MODEL_ALIASES)
    return values if current_model in values else (*values, current_model)


def _show_entries(menu: QComboBox, values: Sequence[str], current_value: str) -> None:
    # An open menu must not change under the mouse of the owner.
    if menu.view().isVisible():
        return
    shown_values = [menu.itemData(index) for index in range(menu.count())]
    menu.blockSignals(True)
    try:
        if shown_values != list(values):
            menu.clear()
            for value in values:
                menu.addItem(value or DEFAULT_ENTRY, value)
        # A value that the owner wrote by hand and that Jarvia cannot use shows as the default.
        menu.setCurrentIndex(values.index(current_value) if current_value in values else 0)
    finally:
        menu.blockSignals(False)


def _show_one_entry(menu: QComboBox, text: str, tip: str) -> None:
    """Show one entry that names no value, so that the next `refresh` fills the menu again."""
    menu.blockSignals(True)
    try:
        menu.clear()
        menu.addItem(text, None)
        menu.setCurrentIndex(0)
    finally:
        menu.blockSignals(False)
    menu.setEnabled(False)
    menu.setToolTip(tip)


def _show_session_entries(
    menu: QComboBox, current_text: str, values: Sequence[str], tip: str
) -> None:
    """Show what the session has now on top, where it names no value, and the values below."""
    menu.setToolTip(tip)
    # An open menu must not change under the mouse of the owner.
    if menu.view().isVisible():
        return
    menu.blockSignals(True)
    try:
        menu.clear()
        menu.addItem(current_text, None)
        for value in values:
            menu.addItem(value, value)
        menu.setCurrentIndex(0)
    finally:
        menu.blockSignals(False)


def _menu(object_name: str, tip: str) -> QComboBox:
    menu = QComboBox()
    menu.setObjectName(object_name)
    menu.setToolTip(tip)
    menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    menu.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    return menu

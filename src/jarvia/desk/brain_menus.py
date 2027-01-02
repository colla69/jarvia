"""Two small menus in the top bar: the model and the effort of the helper."""

from collections.abc import Callable, Sequence
from typing import Protocol

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QWidget

from jarvia.claude_brain import BrainChoice
from jarvia.settings.brain import EFFORT_LEVELS, MODEL_ALIASES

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


class BrainMenus(QWidget):
    """Shows the choice in the settings, and writes a new choice there.

    A running brain follows the settings file, so the menus never talk to the brain. The
    first entry of each menu is `Default`. The menu of the models also lists the value in the
    settings when it is not one of the aliases.

    While the owner is connected to another session, the menus show that session instead and
    are greyed out: Jarvia cannot change the model of a running session.

    Example:
        menus = BrainMenus(BrainSettingsFile(config_path), window.show_note)
        menus.report_answering_model("claude-sonnet-5-5")  # from any thread
        menus.show_session("alpha", "claude-opus-5-5")
        menus.show_helper()
    """

    _model_named = Signal(str)

    def __init__(self, settings: BrainSettings, report_note: Callable[[str], None]) -> None:
        super().__init__()
        self._settings = settings
        self._report_note = report_note
        self._helper_model_tip = MODEL_TIP
        # The name of the connected session that the menus show, or None for the helper.
        self._shown_session: str | None = None
        self._model_menu = _menu("modelMenu", MODEL_TIP)
        self._effort_menu = _menu("effortMenu", EFFORT_TIP)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._model_menu)
        layout.addWidget(self._effort_menu)
        self._model_menu.activated.connect(self._choose_model)
        self._effort_menu.activated.connect(self._choose_effort)
        self._model_named.connect(self._show_answering_model)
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

    def show_session(self, session_name: str, model_name: str) -> None:
        """Show the model of a connected session, greyed out. An empty name shows `?`.

        The effort of another session is not in its conversation, so it shows `?`.
        """
        self._shown_session = session_name
        _show_one_entry(
            self._model_menu,
            model_name or UNKNOWN_ENTRY,
            SESSION_MODEL_TIP.format(name=session_name),
        )
        _show_one_entry(
            self._effort_menu, UNKNOWN_ENTRY, SESSION_EFFORT_TIP.format(name=session_name)
        )

    def show_helper(self) -> None:
        """Show the choice of the helper again, and let the owner change it."""
        if self._shown_session is None:
            return
        self._shown_session = None
        self._model_menu.setEnabled(True)
        self._effort_menu.setEnabled(True)
        self._model_menu.setToolTip(self._helper_model_tip)
        self._effort_menu.setToolTip(EFFORT_TIP)
        self.refresh()

    def _choose_model(self, index: int) -> None:
        self._show_note_of(self._settings.choose_model(self._model_menu.itemData(index)))

    def _choose_effort(self, index: int) -> None:
        self._show_note_of(self._settings.choose_effort(self._effort_menu.itemData(index)))

    def _show_note_of(self, note: str) -> None:
        if note:
            self._report_note(note)
        self.refresh()

    def _show_answering_model(self, model_name: str) -> None:
        self._helper_model_tip = ANSWERING_MODEL_TIP.format(name=model_name)
        if self._shown_session is None:
            self._model_menu.setToolTip(self._helper_model_tip)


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


def _menu(object_name: str, tip: str) -> QComboBox:
    menu = QComboBox()
    menu.setObjectName(object_name)
    menu.setToolTip(tip)
    menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    menu.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    return menu

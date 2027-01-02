"""The model and the effort of the helper, as they stand in the settings file."""

import json
from pathlib import Path

from jarvia.claude_brain import BrainChoice
from jarvia.settings._checks import ConfigError
from jarvia.settings.brain import is_usable_model
from jarvia.settings_file import change_setting, current_setting

MODEL_KEY = "brain.model"
EFFORT_KEY = "brain.effort"
NOT_WRITTEN_NOTE = "I could not change the setting: {problem}"


class BrainSettingsFile:
    """Reads and writes `brain.model` and `brain.effort`. A running brain follows the file.

    Example:
        settings = BrainSettingsFile(config_path)
        settings.choose_model("sonnet")
        settings.current_choice()  # BrainChoice(model="sonnet", effort="")
    """

    def __init__(self, config_path: Path) -> None:
        self._config_path = config_path

    def current_choice(self) -> BrainChoice:
        """The choice in the file. A file that cannot be read gives the default choice."""
        try:
            model = current_setting(self._config_path, MODEL_KEY)
            effort = current_setting(self._config_path, EFFORT_KEY)
        except ConfigError:
            return BrainChoice()
        usable_model = model if is_usable_model(model) else ""
        return BrainChoice(usable_model, _text_or_empty(effort))

    def choose_model(self, model: str) -> str:
        """Write the model. Give a note for the owner when it could not be written, or ""."""
        return self._write(MODEL_KEY, model)

    def choose_effort(self, effort: str) -> str:
        """Write the effort. Give a note for the owner when it could not be written, or ""."""
        return self._write(EFFORT_KEY, effort)

    def _write(self, key: str, value: str) -> str:
        try:
            # In quotes, so that the text stays a text, such as "[1m]" in a model name.
            change_setting(self._config_path, key, json.dumps(value))
        except ConfigError as error:
            return NOT_WRITTEN_NOTE.format(problem=error)
        return ""


def _text_or_empty(setting: object) -> str:
    return setting if isinstance(setting, str) else ""

"""The `[brain]` section: the `claude` command that Jarvia starts."""

import re
from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, reject_unknown_keys

SECTION = "brain"

DEFAULT_COMMAND = "claude"
# Empty means what Claude Code itself uses.
DEFAULT_MODEL = ""
DEFAULT_EFFORT = ""
MODEL_ALIASES = ("opus", "sonnet", "haiku", "fable")
# From the least to the most, so that "think harder" can move one step.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
# No `-` at the start, so that the value can never become another argument of `claude`.
_MODEL_PATTERN = re.compile(r"[A-Za-z0-9._\[\]][A-Za-z0-9._\-\[\]]*")

EXAMPLE = f"""\
[brain]
# The command that starts Claude Code.
command = "{DEFAULT_COMMAND}"
# More arguments for that command. They are changed by hand only.
extra_args = []
# The model of the helper: an alias such as {", ".join(MODEL_ALIASES)}, or the full name of a
# model. Empty means what Claude Code itself uses.
model = "{DEFAULT_MODEL}"
# How hard the helper thinks: {", ".join(EFFORT_LEVELS)}. Empty means what Claude Code itself uses.
effort = "{DEFAULT_EFFORT}"
"""


@dataclass(frozen=True)
class BrainConfig:
    command: str
    extra_args: tuple[str, ...]
    model: str = DEFAULT_MODEL
    effort: str = DEFAULT_EFFORT


def from_table(table: dict) -> BrainConfig:
    if "folder" in table:
        raise ConfigError(
            "brain.folder is no longer a setting. "
            "Set the environment variable JARVIA_HOME to move the helper folder."
        )
    reject_unknown_keys(
        table, known_keys={"command", "extra_args", "model", "effort"}, prefix="brain."
    )

    command = table.get("command", DEFAULT_COMMAND)
    if not isinstance(command, str):
        raise ConfigError("brain.command must be a text in quotes")
    extra_args = table.get("extra_args", [])
    if not isinstance(extra_args, list) or not all(isinstance(arg, str) for arg in extra_args):
        raise ConfigError("brain.extra_args must be a list of texts in quotes")
    return BrainConfig(
        command,
        tuple(extra_args),
        model=_model(table.get("model", DEFAULT_MODEL)),
        effort=_effort(table.get("effort", DEFAULT_EFFORT)),
    )


def is_usable_model(setting: object) -> bool:
    """True for an empty text or a model name that can safely go to `claude --model`."""
    return isinstance(setting, str) and (not setting or bool(_MODEL_PATTERN.fullmatch(setting)))


def _model(setting: object) -> str:
    if not isinstance(setting, str):
        raise ConfigError("brain.model must be a text in quotes")
    if not is_usable_model(setting):
        raise ConfigError(
            "brain.model may hold only letters, digits, '.', '-', '_', '[' and ']', "
            "and must not start with '-'"
        )
    return setting


def _effort(setting: object) -> str:
    if setting != DEFAULT_EFFORT and setting not in EFFORT_LEVELS:
        raise ConfigError(f"brain.effort must be empty or one of {', '.join(EFFORT_LEVELS)}")
    return setting

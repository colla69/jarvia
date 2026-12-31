"""The `[brain]` section: the `claude` command that Jarvia starts."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, reject_unknown_keys

SECTION = "brain"

DEFAULT_COMMAND = "claude"

EXAMPLE = f"""\
[brain]
# The command that starts Claude Code.
command = "{DEFAULT_COMMAND}"
# More arguments for that command, such as ["--model", "sonnet"].
extra_args = []
"""


@dataclass(frozen=True)
class BrainConfig:
    command: str
    extra_args: tuple[str, ...]


def from_table(table: dict) -> BrainConfig:
    if "folder" in table:
        raise ConfigError(
            "brain.folder is no longer a setting. "
            "Set the environment variable JARVIA_HOME to move the helper folder."
        )
    reject_unknown_keys(table, known_keys={"command", "extra_args"}, prefix="brain.")

    command = table.get("command", DEFAULT_COMMAND)
    if not isinstance(command, str):
        raise ConfigError("brain.command must be a text in quotes")
    extra_args = table.get("extra_args", [])
    if not isinstance(extra_args, list) or not all(isinstance(arg, str) for arg in extra_args):
        raise ConfigError("brain.extra_args must be a list of texts in quotes")
    return BrainConfig(command, tuple(extra_args))

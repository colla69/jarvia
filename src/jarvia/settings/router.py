"""The `[router]` section: the small model that sorts the owner's lines while connected."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, non_empty_text, reject_unknown_keys, true_or_false

SECTION = "router"
DEFAULT_ENABLED = True
DEFAULT_MODEL = "haiku"
DEFAULT_TIMEOUT_SECONDS = 3.0
SHORTEST_TIMEOUT_SECONDS = 0.5
LONGEST_TIMEOUT_SECONDS = 30.0
EXAMPLE = f"""\
[router]
# While you are connected to a session, a small model decides whether a line goes to the session,
# ends the connection, connects to another session or is for Jarvia. false sends every line to the
# session; then you go back with a click. The same model files each line in its thread; false files
# all talk in the thread `general`.
enabled = {str(DEFAULT_ENABLED).lower()}
# The model that `claude --model` gets.
model = "{DEFAULT_MODEL}"
# Without an answer in this many seconds, the line goes to the session. From
# {SHORTEST_TIMEOUT_SECONDS} to {LONGEST_TIMEOUT_SECONDS}.
timeout_seconds = {DEFAULT_TIMEOUT_SECONDS}
"""


@dataclass(frozen=True)
class RouterConfig:
    enabled: bool
    model: str
    timeout_seconds: float


def from_table(table: dict) -> RouterConfig:
    reject_unknown_keys(table, known_keys={"enabled", "model", "timeout_seconds"}, prefix="router.")
    return RouterConfig(
        enabled=true_or_false(table.get("enabled", DEFAULT_ENABLED), key="router.enabled"),
        model=non_empty_text(table.get("model", DEFAULT_MODEL), key="router.model"),
        timeout_seconds=_timeout_seconds(table.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)),
    )


def _timeout_seconds(setting: object) -> float:
    # In Python, true and false count as numbers too. "Not <=" also refuses TOML's nan.
    is_number = isinstance(setting, int | float) and not isinstance(setting, bool)
    if not is_number or not SHORTEST_TIMEOUT_SECONDS <= setting <= LONGEST_TIMEOUT_SECONDS:
        raise ConfigError(
            f"router.timeout_seconds must be a number from {SHORTEST_TIMEOUT_SECONDS} "
            f"to {LONGEST_TIMEOUT_SECONDS}"
        )
    return setting

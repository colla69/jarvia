"""The `[tidy]` section: the model that tidies the threads in the background."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, non_empty_text, reject_unknown_keys, true_or_false

SECTION = "tidy"
DEFAULT_ENABLED = True
DEFAULT_MODEL = "sonnet"
DEFAULT_EVERY_MINUTES = 15
DEFAULT_TIMEOUT_SECONDS = 120
EVERY_MINUTES_RANGE = (1, 1440)
TIMEOUT_SECONDS_RANGE = (10, 600)
EXAMPLE = f"""\
[tidy]
# A model reads the threads now and then, moves lines to the thread where they belong, merges
# two threads about the same thing and renames a topic. false leaves every line where it was
# filed.
enabled = {str(DEFAULT_ENABLED).lower()}
# The model that `claude --model` gets. The pass runs in the background, so it can be a
# larger model than the one of [router].
model = "{DEFAULT_MODEL}"
# A pass runs this often, and only when the threads changed. From {EVERY_MINUTES_RANGE[0]} to \
{EVERY_MINUTES_RANGE[1]}.
every_minutes = {DEFAULT_EVERY_MINUTES}
# A pass without an answer in this many seconds changes nothing. From \
{TIMEOUT_SECONDS_RANGE[0]} to {TIMEOUT_SECONDS_RANGE[1]}.
timeout_seconds = {DEFAULT_TIMEOUT_SECONDS}
"""


@dataclass(frozen=True)
class TidyConfig:
    enabled: bool
    model: str
    every_minutes: float
    timeout_seconds: float


def from_table(table: dict) -> TidyConfig:
    reject_unknown_keys(
        table,
        known_keys={"enabled", "model", "every_minutes", "timeout_seconds"},
        prefix="tidy.",
    )
    return TidyConfig(
        enabled=true_or_false(table.get("enabled", DEFAULT_ENABLED), key="tidy.enabled"),
        model=non_empty_text(table.get("model", DEFAULT_MODEL), key="tidy.model"),
        every_minutes=_number_within(
            EVERY_MINUTES_RANGE,
            table.get("every_minutes", DEFAULT_EVERY_MINUTES),
            key="tidy.every_minutes",
        ),
        timeout_seconds=_number_within(
            TIMEOUT_SECONDS_RANGE,
            table.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
            key="tidy.timeout_seconds",
        ),
    )


def _number_within(allowed: tuple[float, float], setting: object, key: str) -> float:
    lowest, highest = allowed
    # In Python, true and false count as numbers too. "Not <=" also refuses TOML's nan.
    is_number = isinstance(setting, int | float) and not isinstance(setting, bool)
    if not is_number or not lowest <= setting <= highest:
        raise ConfigError(f"{key} must be a number from {lowest} to {highest}")
    return setting

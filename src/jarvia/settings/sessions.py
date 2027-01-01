"""The `[sessions]` section: how often the left column of the window looks for sessions."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, reject_unknown_keys

SECTION = "sessions"
DEFAULT_LOCAL_EVERY_SECONDS = 5
DEFAULT_HELPER_EVERY_MINUTES = 5
LOCAL_EVERY_SECONDS_RANGE = (2, 300)
HELPER_EVERY_MINUTES_RANGE = (1, 120)
EXAMPLE = f"""\
[sessions]
# The seconds between two looks at the sessions of this machine, {LOCAL_EVERY_SECONDS_RANGE[0]} \
to {LOCAL_EVERY_SECONDS_RANGE[1]}. 0 means never.
local_every_seconds = {DEFAULT_LOCAL_EVERY_SECONDS}
# The minutes between two questions to the helper for the sessions of every machine, \
{HELPER_EVERY_MINUTES_RANGE[0]} to {HELPER_EVERY_MINUTES_RANGE[1]}. 0 means never.
helper_every_minutes = {DEFAULT_HELPER_EVERY_MINUTES}
"""


@dataclass(frozen=True)
class SessionsConfig:
    # 0 turns the reading of this machine off.
    local_every_seconds: float
    # 0 turns the asking of the helper off.
    helper_every_minutes: float


def from_table(table: dict) -> SessionsConfig:
    reject_unknown_keys(
        table, known_keys={"local_every_seconds", "helper_every_minutes"}, prefix="sessions."
    )
    return SessionsConfig(
        local_every_seconds=_zero_or_within(
            LOCAL_EVERY_SECONDS_RANGE,
            table.get("local_every_seconds", DEFAULT_LOCAL_EVERY_SECONDS),
            key="sessions.local_every_seconds",
        ),
        helper_every_minutes=_zero_or_within(
            HELPER_EVERY_MINUTES_RANGE,
            table.get("helper_every_minutes", DEFAULT_HELPER_EVERY_MINUTES),
            key="sessions.helper_every_minutes",
        ),
    )


def _zero_or_within(allowed: tuple[float, float], setting: object, key: str) -> float:
    lowest, highest = allowed
    # In Python, true and false count as numbers too. The comparisons also refuse TOML's nan.
    is_number = isinstance(setting, int | float) and not isinstance(setting, bool)
    if not is_number or not (setting == 0 or lowest <= setting <= highest):
        raise ConfigError(f"{key} must be 0 or a number from {lowest} to {highest}")
    return setting

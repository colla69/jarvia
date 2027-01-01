"""The `[ears]` section: the microphone, and how long a pause ends what the owner says."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, number_of_at_least, reject_unknown_keys

DEFAULT_PAUSE_SECONDS = 1.0
DEFAULT_RENEW_SECONDS = 1.0
SHORTEST_PAUSE_SECONDS = 0.1
LONGEST_PAUSE_SECONDS = 10

SECTION = "ears"
EXAMPLE = f"""\
[ears]
# The name of the microphone, or a part of it. Empty means the default one of the system.
# On Linux, a name from `jarvia voice devices` that starts with "system:" moves only Jarvia.
device = ""
# After this many seconds of silence, Jarvia takes what you said as finished.
pause_seconds = {DEFAULT_PAUSE_SECONDS}
# While you speak, Jarvia shows what it has heard so far, and renews it this often.
renew_seconds = {DEFAULT_RENEW_SECONDS}
"""


@dataclass(frozen=True)
class EarsConfig:
    device: str
    pause_seconds: float
    renew_seconds: float = DEFAULT_RENEW_SECONDS


def from_table(table: dict) -> EarsConfig:
    known_keys = {"device", "pause_seconds", "renew_seconds"}
    reject_unknown_keys(table, known_keys=known_keys, prefix="ears.")
    device = table.get("device", "")
    if not isinstance(device, str):
        raise ConfigError("ears.device must be a text in quotes")
    return EarsConfig(
        device=device.strip(),
        pause_seconds=_seconds(table, "pause_seconds", DEFAULT_PAUSE_SECONDS),
        renew_seconds=_seconds(table, "renew_seconds", DEFAULT_RENEW_SECONDS),
    )


def _seconds(table: dict, name: str, default: float) -> float:
    key = f"ears.{name}"
    setting = table.get(name, default)
    seconds = number_of_at_least(SHORTEST_PAUSE_SECONDS, setting, key)
    if seconds > LONGEST_PAUSE_SECONDS:
        raise ConfigError(f"{key} must be {LONGEST_PAUSE_SECONDS} or less")
    return seconds

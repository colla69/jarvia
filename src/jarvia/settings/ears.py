"""The `[ears]` section: the microphone, and how long a pause ends what the owner says."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, number_of_at_least, reject_unknown_keys

DEFAULT_PAUSE_SECONDS = 0.8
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
"""


@dataclass(frozen=True)
class EarsConfig:
    device: str
    pause_seconds: float


def from_table(table: dict) -> EarsConfig:
    reject_unknown_keys(table, known_keys={"device", "pause_seconds"}, prefix="ears.")
    device = table.get("device", "")
    if not isinstance(device, str):
        raise ConfigError("ears.device must be a text in quotes")
    return EarsConfig(
        device=device.strip(),
        pause_seconds=_pause_seconds(table.get("pause_seconds", DEFAULT_PAUSE_SECONDS)),
    )


def _pause_seconds(setting: object) -> float:
    key = "ears.pause_seconds"
    seconds = number_of_at_least(SHORTEST_PAUSE_SECONDS, setting, key)
    if seconds > LONGEST_PAUSE_SECONDS:
        raise ConfigError(f"{key} must be {LONGEST_PAUSE_SECONDS} or less")
    return seconds

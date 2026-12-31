"""The `[mouth]` section: the voice that Jarvia speaks with, how fast, and on which output."""

from dataclasses import dataclass

from jarvia.settings._checks import ConfigError, non_empty_text, reject_unknown_keys
from jarvia.voice.piper_engine import DEFAULT_SPEED, DEFAULT_VOICE

SECTION = "mouth"
EXAMPLE = f"""\
[mouth]
# The Piper voice. Its files lie in the folder "models" in the helper folder.
voice = "{DEFAULT_VOICE}"
# How fast Jarvia speaks. 1.0 is the voice's own speed, a higher number is faster.
speed = {DEFAULT_SPEED}
# The name of the sound output. Empty means the system default.
device = ""
"""


@dataclass(frozen=True)
class MouthConfig:
    voice: str
    speed: float
    device: str


def from_table(table: dict) -> MouthConfig:
    reject_unknown_keys(table, known_keys={"voice", "speed", "device"}, prefix="mouth.")
    return MouthConfig(
        voice=non_empty_text(table.get("voice", DEFAULT_VOICE), key="mouth.voice"),
        speed=_positive_number(table.get("speed", DEFAULT_SPEED), key="mouth.speed"),
        device=_text(table.get("device", ""), key="mouth.device"),
    )


def _positive_number(setting: object, key: str) -> float:
    # In Python, true and false count as numbers too. "Not >" also refuses TOML's nan.
    is_number = isinstance(setting, int | float) and not isinstance(setting, bool)
    if not is_number or not setting > 0:
        raise ConfigError(f"{key} must be a number above 0")
    return setting


def _text(setting: object, key: str) -> str:
    if not isinstance(setting, str):
        raise ConfigError(f"{key} must be a text in quotes")
    return setting

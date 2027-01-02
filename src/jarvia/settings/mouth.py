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
# On Linux, a name from `jarvia voice devices` that starts with "system:" moves only Jarvia.
device = ""
# Whether the pace, liveliness, volume and pauses follow the mood of a sentence.
moods = true
# How many chunks of speech Piper makes at the same time, from 1 to 4.
# `jarvia voice speed` shows which number is the fastest on this machine.
parallel_chunks = 1
"""


@dataclass(frozen=True)
class MouthConfig:
    voice: str
    speed: float
    device: str
    moods: bool = True
    parallel_chunks: int = 1


def from_table(table: dict) -> MouthConfig:
    reject_unknown_keys(
        table,
        known_keys={"voice", "speed", "device", "moods", "parallel_chunks"},
        prefix="mouth.",
    )
    return MouthConfig(
        voice=_name_without_path(table.get("voice", DEFAULT_VOICE), key="mouth.voice"),
        speed=_positive_number(table.get("speed", DEFAULT_SPEED), key="mouth.speed"),
        device=_text(table.get("device", ""), key="mouth.device"),
        moods=_true_or_false(table.get("moods", True), key="mouth.moods"),
        parallel_chunks=_whole_number_from_1_to_4(
            table.get("parallel_chunks", 1), key="mouth.parallel_chunks"
        ),
    )


def _whole_number_from_1_to_4(setting: object, key: str) -> int:
    # In Python, true and false count as whole numbers too.
    is_whole_number = isinstance(setting, int) and not isinstance(setting, bool)
    if not is_whole_number or not 1 <= setting <= 4:
        raise ConfigError(f"{key} must be a whole number from 1 to 4")
    return setting


def _true_or_false(setting: object, key: str) -> bool:
    if not isinstance(setting, bool):
        raise ConfigError(f"{key} must be true or false")
    return setting


def _name_without_path(setting: object, key: str) -> str:
    name = non_empty_text(setting, key)
    # The name becomes a file in the models folder. A path would lead out of that folder.
    if "/" in name or "\\" in name:
        raise ConfigError(f"{key} must be a name, not a path")
    return name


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

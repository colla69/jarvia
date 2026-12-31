"""The `[voice]` section: whether `jarvia run` hears and speaks through the headset."""

from dataclasses import dataclass

from jarvia.settings._checks import reject_unknown_keys, true_or_false

SECTION = "voice"
EXAMPLE = """\
[voice]
# With true, `jarvia run` hears you through the microphone and speaks its answers aloud.
enabled = false
"""


@dataclass(frozen=True)
class VoiceConfig:
    enabled: bool


def from_table(table: dict) -> VoiceConfig:
    reject_unknown_keys(table, known_keys={"enabled"}, prefix="voice.")
    return VoiceConfig(enabled=true_or_false(table.get("enabled", False), key="voice.enabled"))

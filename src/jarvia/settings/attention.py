"""The `[attention]` section: the names that Jarvia listens to, and for how long."""

import json
from dataclasses import dataclass

from jarvia.attention import DEFAULT_NAMES, DEFAULT_WINDOW_SECONDS
from jarvia.settings._checks import non_empty_texts, number_of_zero_or_more, reject_unknown_keys

SECTION = "attention"
EXAMPLE = f"""\
[attention]
# The names that the later voice mode listens to, with those that speech recognition mishears.
names = {json.dumps(DEFAULT_NAMES)}
# The seconds in which the later voice mode takes a follow-up without the name.
window_seconds = {DEFAULT_WINDOW_SECONDS}
"""


@dataclass(frozen=True)
class AttentionConfig:
    names: tuple[str, ...]
    window_seconds: float


def from_table(table: dict) -> AttentionConfig:
    reject_unknown_keys(table, known_keys={"names", "window_seconds"}, prefix="attention.")
    return AttentionConfig(
        names=non_empty_texts(table.get("names", list(DEFAULT_NAMES)), key="attention.names"),
        window_seconds=number_of_zero_or_more(
            table.get("window_seconds", DEFAULT_WINDOW_SECONDS), key="attention.window_seconds"
        ),
    )

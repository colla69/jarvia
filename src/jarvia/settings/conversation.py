"""The `[conversation]` section: how long an answer may take before Jarvia says so."""

from dataclasses import dataclass

from jarvia.patience import DEFAULT_ACKNOWLEDGE_AFTER_SECONDS
from jarvia.settings._checks import number_of_zero_or_more, reject_unknown_keys

SECTION = "conversation"
EXAMPLE = f"""\
[conversation]
# When an answer takes longer than this many seconds, Jarvia says "One moment".
acknowledge_after_seconds = {DEFAULT_ACKNOWLEDGE_AFTER_SECONDS}
"""


@dataclass(frozen=True)
class ConversationConfig:
    acknowledge_after_seconds: float


def from_table(table: dict) -> ConversationConfig:
    reject_unknown_keys(table, known_keys={"acknowledge_after_seconds"}, prefix="conversation.")
    return ConversationConfig(
        acknowledge_after_seconds=number_of_zero_or_more(
            table.get("acknowledge_after_seconds", DEFAULT_ACKNOWLEDGE_AFTER_SECONDS),
            key="conversation.acknowledge_after_seconds",
        )
    )

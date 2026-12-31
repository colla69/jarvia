"""The `[waiting]` section: how Jarvia reports a wait for the reply of another session."""

from dataclasses import dataclass

from jarvia.settings._checks import number_of_zero_or_more, reject_unknown_keys

SECTION = "waiting"
DEFAULT_UPDATE_EVERY_SECONDS = 120
DEFAULT_ASK_AFTER_SECONDS = 900
EXAMPLE = f"""\
[waiting]
# While Jarvia waits for another session, it says so again after this many seconds. 0 means never.
update_every_seconds = {DEFAULT_UPDATE_EVERY_SECONDS}
# After this many seconds without a reply, Jarvia asks whether to go on waiting. 0 means never.
ask_after_seconds = {DEFAULT_ASK_AFTER_SECONDS}
"""


@dataclass(frozen=True)
class WaitingConfig:
    update_every_seconds: float
    ask_after_seconds: float


def from_table(table: dict) -> WaitingConfig:
    reject_unknown_keys(
        table, known_keys={"update_every_seconds", "ask_after_seconds"}, prefix="waiting."
    )
    return WaitingConfig(
        update_every_seconds=number_of_zero_or_more(
            table.get("update_every_seconds", DEFAULT_UPDATE_EVERY_SECONDS),
            key="waiting.update_every_seconds",
        ),
        ask_after_seconds=number_of_zero_or_more(
            table.get("ask_after_seconds", DEFAULT_ASK_AFTER_SECONDS),
            key="waiting.ask_after_seconds",
        ),
    )

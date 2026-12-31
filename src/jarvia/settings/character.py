"""The `[character]` section: the name of the assistant and how it addresses the owner."""

from dataclasses import dataclass

from jarvia.character import DEFAULT_ADDRESS, DEFAULT_NAME
from jarvia.settings._checks import non_empty_text, reject_unknown_keys

SECTION = "character"
EXAMPLE = f"""\
[character]
# The name of the assistant.
name = "{DEFAULT_NAME}"
# How the assistant addresses you.
address = "{DEFAULT_ADDRESS}"
"""


@dataclass(frozen=True)
class CharacterConfig:
    name: str
    address: str


def from_table(table: dict) -> CharacterConfig:
    reject_unknown_keys(table, known_keys={"name", "address"}, prefix="character.")
    return CharacterConfig(
        name=non_empty_text(table.get("name", DEFAULT_NAME), key="character.name"),
        address=non_empty_text(table.get("address", DEFAULT_ADDRESS), key="character.address"),
    )

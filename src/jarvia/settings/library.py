"""The `[library]` section: the folder with the owner's books."""

import os
from dataclasses import dataclass
from pathlib import Path

from jarvia.settings._checks import ConfigError, reject_unknown_keys

SECTION = "library"
EXAMPLE = """\
[library]
# The folder with your books, such as "~/Books". Without one, Jarvia knows no books.
folder = ""
"""


@dataclass(frozen=True)
class LibraryConfig:
    folder: Path | None


def from_table(table: dict) -> LibraryConfig:
    reject_unknown_keys(table, known_keys={"folder"}, prefix="library.")
    setting = table.get("folder", "")
    if not isinstance(setting, str):
        raise ConfigError("library.folder must be a text in quotes")
    if not setting.strip():
        return LibraryConfig(folder=None)
    # os.path.expanduser never raises for an unknown "~user", but Path.expanduser does.
    folder = os.path.expanduser(setting)
    if not os.path.isabs(folder):
        raise ConfigError(f'library.folder must start with "/" or "~/": "{setting}"')
    return LibraryConfig(folder=Path(folder))

"""Reading and using the programs of the desktop by name, the same on every system.

The helper lists the programs with a window, reads the items of one of them, such as buttons,
list items and fields, each with a number, and presses one by its number. The screen stays the
fallback.

    apps = apps_of_this_system()
    [program] = matching_programs(apps.programs(), "settings")
    items = apps.items(program)
    apps.press(items[0])
"""

import sys
from dataclasses import dataclass
from typing import Protocol


class AppError(Exception):
    """Why Jarvia could not read or use a program, in one sentence for the owner."""


@dataclass(frozen=True)
class Program:
    """One program with at least one window. `index` is its place among the programs."""

    index: int
    name: str
    window_titles: tuple[str, ...]


@dataclass(frozen=True)
class AppItem:
    """One button, list item or field of a program. `path` holds the child indexes from the
    desktop down, so its first index is the one of the program."""

    number: int
    role: str
    name: str
    path: tuple[int, ...]
    window_title: str
    program_name: str
    can_press: bool = True
    is_in_terminal: bool = False


class Apps(Protocol):
    """What one system offers. `jarvia.app_linux` holds the one for Linux."""

    def programs(self) -> list[Program]:
        """Each program with a window, without Jarvia itself."""
        ...

    def items(self, program: Program) -> list[AppItem]:
        """The items that show in the windows of the program."""
        ...

    def press(self, item: AppItem) -> str:
        """Press the item, and give the title that its window has afterwards."""
        ...

    def focus(self, item: AppItem) -> bool:
        """Put the keyboard on the item, and say whether its window is now in front."""
        ...


def apps_of_this_system() -> Apps:
    if sys.platform == "linux":
        from jarvia.app_linux import LinuxApps

        return LinuxApps()
    raise AppError("Jarvia cannot read the programs on this system yet, only on Linux.")


def matching_programs(programs: list[Program], wanted: str) -> list[Program]:
    """The programs whose name or one of whose window titles holds `wanted`, in any case."""
    lowered = wanted.casefold()
    return [
        program
        for program in programs
        if lowered in program.name.casefold()
        or any(lowered in title.casefold() for title in program.window_titles)
    ]

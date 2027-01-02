"""Seeing the screen and using it with a pointer and a keyboard, the same on every system.

The helper looks at a picture of one screen and names a point in that picture. `ScreenControl`
turns the point into a position of the desktop and hands it to the `Desktop` of this system.
Every picture is `PICTURE_WIDTH` wide, so a point means the same place in each of them.

    control = ScreenControl(desktop_of_this_system())
    [look] = control.look(folder, screen_number=2)
    control.click(2, PicturePoint(640, 360), PointerButton.LEFT)
"""

import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

PICTURE_WIDTH = 1280
MOST_SCROLL_NOTCHES = 30

KEY_NAMES = frozenset(
    [
        *"abcdefghijklmnopqrstuvwxyz0123456789",
        *(f"f{number}" for number in range(1, 13)),
        *("ctrl", "shift", "alt", "super"),
        *("enter", "escape", "tab", "space", "backspace", "delete", "insert"),
        *("up", "down", "left", "right", "home", "end", "pageup", "pagedown"),
    ]
)


class ScreenError(Exception):
    """Why Jarvia could not see or use the screen, in one sentence for the owner."""


class PointerButton(Enum):
    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"


@dataclass(frozen=True)
class ScreenArea:
    """The part of the desktop that one screen shows, in the desktop's own units."""

    left: int
    top: int
    width: int
    height: int

    @property
    def picture_height(self) -> int:
        return round(PICTURE_WIDTH * self.height / self.width)


@dataclass(frozen=True)
class PicturePoint:
    """A point in the picture of a screen, counted from the picture's top left corner."""

    x: int
    y: int


@dataclass(frozen=True)
class DesktopPoint:
    """A point of the desktop, counted from the top left corner of all screens together."""

    x: int
    y: int


@dataclass(frozen=True)
class Look:
    """One picture that `ScreenControl.look` saved."""

    screen_number: int
    picture_file: Path
    picture_height: int


class Desktop(Protocol):
    """What one system offers. `jarvia.screen_linux` holds the one for Linux."""

    def screens(self) -> list[ScreenArea]:
        """The screens from left to right. Two screens that show the same area count once."""
        ...

    def save_picture(self, screen: ScreenArea, picture_file: Path) -> None:
        """Save what the screen shows, with the pointer, `PICTURE_WIDTH` wide."""
        ...

    def click(self, point: DesktopPoint, button: PointerButton, times: int) -> None: ...

    def scroll(self, point: DesktopPoint, notches_down: int) -> None: ...

    def press_together(self, key_names: list[str]) -> None: ...

    def paste(self, text: str, paste_keys: list[str]) -> None:
        """Put the text where the keyboard writes, through the clipboard and these keys."""
        ...


def desktop_of_this_system() -> Desktop:
    if sys.platform == "linux":
        from jarvia.screen_linux import LinuxDesktop

        return LinuxDesktop()
    raise ScreenError("Jarvia cannot see or use the screen on this system yet, only on Linux.")


class ScreenControl:
    def __init__(self, desktop: Desktop) -> None:
        self._desktop = desktop

    def look(self, folder: Path, screen_number: int | None = None) -> list[Look]:
        """Save a picture of the screen with this number, or of each screen without a number."""
        screens = self._desktop.screens()
        if screen_number is None:
            numbers = list(range(1, len(screens) + 1))
        else:
            self._screen(screen_number)
            numbers = [screen_number]
        folder.mkdir(parents=True, exist_ok=True)
        looks = []
        for number in numbers:
            screen = screens[number - 1]
            picture_file = folder / f"screen-{number}.png"
            self._desktop.save_picture(screen, picture_file)
            looks.append(Look(number, picture_file, screen.picture_height))
        return looks

    def click(
        self, screen_number: int, point: PicturePoint, button: PointerButton, times: int = 1
    ) -> None:
        self._desktop.click(self._desktop_point(screen_number, point), button, times)

    def scroll(self, screen_number: int, point: PicturePoint, notches_down: int) -> None:
        if notches_down == 0 or abs(notches_down) > MOST_SCROLL_NOTCHES:
            raise ScreenError(
                f"Scroll by 1 to {MOST_SCROLL_NOTCHES} notches, down or with a minus sign up."
            )
        self._desktop.scroll(self._desktop_point(screen_number, point), notches_down)

    def press(self, keys: str) -> None:
        """Press one key such as `enter`, or several together such as `ctrl+shift+t`."""
        self._desktop.press_together(key_names_of(keys))

    def type_text(self, text: str, into_terminal: bool) -> None:
        if not text:
            raise ScreenError("There is no text to type.")
        paste_keys = ["ctrl", "shift", "v"] if into_terminal else ["ctrl", "v"]
        self._desktop.paste(text, paste_keys)

    def _desktop_point(self, screen_number: int, point: PicturePoint) -> DesktopPoint:
        screen = self._screen(screen_number)
        if not (0 <= point.x < PICTURE_WIDTH and 0 <= point.y < screen.picture_height):
            raise ScreenError(
                f"The point {point.x} {point.y} is outside the picture of screen {screen_number}, "
                f"which is {PICTURE_WIDTH} wide and {screen.picture_height} high."
            )
        units_for_each_picture_point = screen.width / PICTURE_WIDTH
        return DesktopPoint(
            screen.left + round(point.x * units_for_each_picture_point),
            screen.top + round(point.y * units_for_each_picture_point),
        )

    def _screen(self, screen_number: int) -> ScreenArea:
        screens = self._desktop.screens()
        if not 1 <= screen_number <= len(screens):
            raise ScreenError(
                f"There is no screen {screen_number}. The screens have the numbers 1 to "
                f"{len(screens)}, from left to right."
            )
        return screens[screen_number - 1]


def key_names_of(keys: str) -> list[str]:
    names = [name.strip().lower() for name in keys.split("+")]
    unknown_names = [name for name in names if name not in KEY_NAMES]
    if unknown_names:
        raise ScreenError(
            f'Unknown key "{unknown_names[0]}". Use a letter, a digit, f1 to f12, ctrl, shift, '
            "alt, super, enter, escape, tab, space, backspace, delete, insert, up, down, left, "
            "right, home, end, pageup or pagedown, joined with + when pressed together."
        )
    return names

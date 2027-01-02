"""The screen of a Linux desktop with KDE Plasma: the `Desktop` of `jarvia.screen_control`.

`spectacle` takes the picture, a virtual pointer and keyboard of `jarvia.virtual_input` do the
clicking and the keys, and the clipboard of Plasma carries the text. Typing letter by letter would
depend on the keyboard layout, and pasting does not.
"""

import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from jarvia.screen_control import (
    PICTURE_WIDTH,
    DesktopPoint,
    PointerButton,
    ScreenArea,
    ScreenError,
)
from jarvia.virtual_input import (
    BUTTON_LEFT,
    BUTTON_MIDDLE,
    BUTTON_RIGHT,
    UINPUT_PATH,
    VirtualKeyboard,
    VirtualPointer,
)

_BUTTON_CODES = {
    PointerButton.LEFT: BUTTON_LEFT,
    PointerButton.RIGHT: BUTTON_RIGHT,
    PointerButton.MIDDLE: BUTTON_MIDDLE,
}
_SECONDS_FOR_ONE_PROGRAM = 20
_SECONDS_UNTIL_THE_APP_HAS_READ_THE_CLIPBOARD = 0.4
_KLIPPER = ["qdbus6", "org.kde.klipper", "/klipper"]


class LinuxDesktop:
    def __init__(self) -> None:
        self._screens: list[ScreenArea] | None = None

    def screens(self) -> list[ScreenArea]:
        if self._screens is None:
            self._screens = screens_from_left_to_right(_screen_geometries())
        return self._screens

    def save_picture(self, screen: ScreenArea, picture_file: Path) -> None:
        # Qt is imported here, not at the top, so that a machine without graphics libraries,
        # such as CI, can still import this module and test its pure functions.
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage

        with tempfile.TemporaryDirectory() as folder:
            desktop_file = Path(folder) / "desktop.png"
            _run(
                ["spectacle", "--background", "--nonotify", "--fullscreen", "--pointer"]
                + ["--output", str(desktop_file)]
            )
            desktop_picture = QImage(str(desktop_file))
        if desktop_picture.isNull():
            raise ScreenError("spectacle saved no picture of the desktop.")
        desktop_width, _ = self._desktop_size()
        pixels_for_each_unit = desktop_picture.width() / desktop_width
        screen_picture = desktop_picture.copy(
            round(screen.left * pixels_for_each_unit),
            round(screen.top * pixels_for_each_unit),
            round(screen.width * pixels_for_each_unit),
            round(screen.height * pixels_for_each_unit),
        ).scaledToWidth(PICTURE_WIDTH, Qt.TransformationMode.SmoothTransformation)
        if not screen_picture.save(str(picture_file)):
            raise ScreenError(f"Could not save the picture to {picture_file}.")

    def click(self, point: DesktopPoint, button: PointerButton, times: int) -> None:
        def click_there(pointer: VirtualPointer) -> None:
            pointer.move_to(point.x, point.y)
            for _ in range(times):
                pointer.click(_BUTTON_CODES[button])

        self._with_pointer(click_there)

    def scroll(self, point: DesktopPoint, notches_down: int) -> None:
        def scroll_there(pointer: VirtualPointer) -> None:
            pointer.move_to(point.x, point.y)
            pointer.scroll(notches_down)

        self._with_pointer(scroll_there)

    def press_together(self, key_names: list[str]) -> None:
        try:
            with VirtualKeyboard() as keyboard:
                keyboard.press_together(key_names)
        except OSError as error:
            raise _no_virtual_device(error) from error

    def paste(self, text: str, paste_keys: list[str]) -> None:
        text_before = _run([*_KLIPPER, "getClipboardContents"]).removesuffix("\n")
        _run([*_KLIPPER, "setClipboardContents", text])
        try:
            self.press_together(paste_keys)
            time.sleep(_SECONDS_UNTIL_THE_APP_HAS_READ_THE_CLIPBOARD)
        finally:
            if text_before:
                _run([*_KLIPPER, "setClipboardContents", text_before])
            else:
                _run([*_KLIPPER, "clearClipboardContents"])

    def _with_pointer(self, use: Callable[[VirtualPointer], None]) -> None:
        desktop_width, desktop_height = self._desktop_size()
        try:
            with VirtualPointer(desktop_width, desktop_height) as pointer:
                use(pointer)
        except OSError as error:
            raise _no_virtual_device(error) from error

    def _desktop_size(self) -> tuple[int, int]:
        screens = self.screens()
        return (
            max(screen.left + screen.width for screen in screens),
            max(screen.top + screen.height for screen in screens),
        )


def screens_from_left_to_right(geometries: list[tuple[int, int, int, int]]) -> list[ScreenArea]:
    """The screens with these `(left, top, width, height)`, counted from the desktop's corner.

    Two outputs that show the same area are one screen here.
    """
    if not geometries:
        raise ScreenError("The desktop names no screen.")
    desktop_left = min(left for left, _, _, _ in geometries)
    desktop_top = min(top for _, top, _, _ in geometries)
    return [
        ScreenArea(left - desktop_left, top - desktop_top, width, height)
        for left, top, width, height in sorted(set(geometries))
    ]


def _screen_geometries() -> list[tuple[int, int, int, int]]:
    from PySide6.QtGui import QGuiApplication

    application = QGuiApplication.instance() or QGuiApplication([])
    return [
        (geometry.x(), geometry.y(), geometry.width(), geometry.height())
        for geometry in (screen.geometry() for screen in application.screens())
    ]


def _run(command: list[str]) -> str:
    program = command[0]
    if shutil.which(program) is None:
        raise ScreenError(
            f"The program {program} is missing. Jarvia sees and uses the screen only on KDE Plasma."
        )
    try:
        finished = subprocess.run(
            command, capture_output=True, text=True, timeout=_SECONDS_FOR_ONE_PROGRAM, check=False
        )
    except subprocess.TimeoutExpired as error:
        raise ScreenError(
            f"{program} did not finish in {_SECONDS_FOR_ONE_PROGRAM} seconds."
        ) from error
    if finished.returncode != 0:
        reason = finished.stderr.strip().splitlines()[-1:] or ["it gave no reason"]
        raise ScreenError(f"{program} failed: {reason[0]}")
    return finished.stdout


def _no_virtual_device(error: OSError) -> ScreenError:
    return ScreenError(
        f"Jarvia could not make a virtual pointer or keyboard through {UINPUT_PATH}: "
        f"{error.strerror or error}. Your user needs the right to write to that file."
    )

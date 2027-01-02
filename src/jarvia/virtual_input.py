"""Virtual input devices on Linux: a pointer with absolute positions and a keyboard.

Both are made through `/dev/uinput`, the kernel's door for input devices that a program plays.
The desktop treats them like a graphics tablet and a keyboard that were just plugged in, so they
work under Wayland and X11 alike. A device exists only while its `with` block runs.

    with VirtualPointer(desktop_width=3840, desktop_height=1080) as pointer:
        pointer.move_to(2420, 600)
        pointer.click(BUTTON_LEFT)
"""

import fcntl
import os
import struct
import time
from types import TracebackType

UINPUT_PATH = "/dev/uinput"

# The requests of <linux/uinput.h>.
_SET_EVENT_TYPE = 0x40045564
_SET_KEY = 0x40045565
_SET_RELATIVE_AXIS = 0x40045566
_SET_ABSOLUTE_AXIS = 0x40045567
_CREATE_DEVICE = 0x5501
_DESTROY_DEVICE = 0x5502

# The event types and codes of <linux/input-event-codes.h>.
_EVENT_REPORT = 0
_EVENT_KEY = 1
_EVENT_RELATIVE = 2
_EVENT_ABSOLUTE = 3
_AXIS_X = 0
_AXIS_Y = 1
_WHEEL = 8
BUTTON_LEFT = 0x110
BUTTON_RIGHT = 0x111
BUTTON_MIDDLE = 0x112

# The key at each place of a US keyboard. On another layout, a letter key gives the letter that
# the layout has at that place.
KEY_CODES = {
    "escape": 1,
    **{digit: code for digit, code in zip("1234567890", range(2, 12), strict=True)},
    "backspace": 14,
    "tab": 15,
    **{letter: code for letter, code in zip("qwertyuiop", range(16, 26), strict=True)},
    "enter": 28,
    "ctrl": 29,
    **{letter: code for letter, code in zip("asdfghjkl", range(30, 39), strict=True)},
    "shift": 42,
    **{letter: code for letter, code in zip("zxcvbnm", range(44, 51), strict=True)},
    "alt": 56,
    "space": 57,
    **{f"f{number}": code for number, code in zip(range(1, 11), range(59, 69), strict=True)},
    "f11": 87,
    "f12": 88,
    "home": 102,
    "up": 103,
    "pageup": 104,
    "left": 105,
    "right": 106,
    "end": 107,
    "down": 108,
    "pagedown": 109,
    "insert": 110,
    "delete": 111,
    "super": 125,
}

_DEVICE_NAME_LENGTH = 80
_AXIS_COUNT = 64
_BUS_VIRTUAL = 0x06
# The desktop needs a moment to take up a new device. An event sent before that is lost.
_SECONDS_UNTIL_THE_DESKTOP_KNOWS_THE_DEVICE = 1.0
_SECONDS_BETWEEN_PRESS_AND_RELEASE = 0.05

Event = tuple[int, int, int]


class VirtualDevice:
    """One device in `/dev/uinput`. The subclasses say what it has and what it sends."""

    def __init__(self, description: bytes, abilities: list[tuple[int, int]]) -> None:
        self._description = description
        self._abilities = abilities
        self._file = -1

    def __enter__(self):
        self._file = os.open(UINPUT_PATH, os.O_WRONLY | os.O_NONBLOCK)
        for request, value in self._abilities:
            fcntl.ioctl(self._file, request, value)
        os.write(self._file, self._description)
        fcntl.ioctl(self._file, _CREATE_DEVICE)
        time.sleep(_SECONDS_UNTIL_THE_DESKTOP_KNOWS_THE_DEVICE)
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        # The desktop reads the last events before the device goes.
        time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)
        fcntl.ioctl(self._file, _DESTROY_DEVICE)
        os.close(self._file)

    def send(self, events: list[Event]) -> None:
        """Send the events as one report, which the desktop handles as one moment."""
        os.write(self._file, report_bytes(events))


class VirtualPointer(VirtualDevice):
    """A pointer that goes to a position of the desktop, counted from its top left corner."""

    def __init__(self, desktop_width: int, desktop_height: int) -> None:
        super().__init__(
            pointer_description(desktop_width, desktop_height),
            [
                (_SET_EVENT_TYPE, _EVENT_KEY),
                (_SET_EVENT_TYPE, _EVENT_ABSOLUTE),
                (_SET_EVENT_TYPE, _EVENT_RELATIVE),
                (_SET_KEY, BUTTON_LEFT),
                (_SET_KEY, BUTTON_RIGHT),
                (_SET_KEY, BUTTON_MIDDLE),
                (_SET_ABSOLUTE_AXIS, _AXIS_X),
                (_SET_ABSOLUTE_AXIS, _AXIS_Y),
                (_SET_RELATIVE_AXIS, _WHEEL),
            ],
        )

    def move_to(self, x: int, y: int) -> None:
        # The kernel drops a position that equals the last one, and the desktop then keeps the
        # pointer where the real mouse left it. A step to the neighbouring point first avoids that.
        self.send([(_EVENT_ABSOLUTE, _AXIS_X, x + 1), (_EVENT_ABSOLUTE, _AXIS_Y, y + 1)])
        self.send([(_EVENT_ABSOLUTE, _AXIS_X, x), (_EVENT_ABSOLUTE, _AXIS_Y, y)])
        time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)

    def click(self, button: int) -> None:
        self.send([(_EVENT_KEY, button, 1)])
        time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)
        self.send([(_EVENT_KEY, button, 0)])
        time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)

    def scroll(self, notches_down: int) -> None:
        """Turn the wheel by this many notches. A negative number turns it up."""
        direction = -1 if notches_down > 0 else 1
        for _ in range(abs(notches_down)):
            self.send([(_EVENT_RELATIVE, _WHEEL, direction)])
            time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)


class VirtualKeyboard(VirtualDevice):
    """A keyboard with the keys of `KEY_CODES`."""

    def __init__(self) -> None:
        super().__init__(
            device_description("Jarvia keyboard", largest_x=0, largest_y=0),
            [(_SET_EVENT_TYPE, _EVENT_KEY)] + [(_SET_KEY, code) for code in KEY_CODES.values()],
        )

    def press_together(self, key_names: list[str]) -> None:
        """Press the keys in their order, then release them in the opposite order."""
        codes = [KEY_CODES[name] for name in key_names]
        for code in codes:
            self.send([(_EVENT_KEY, code, 1)])
            time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)
        for code in reversed(codes):
            self.send([(_EVENT_KEY, code, 0)])
            time.sleep(_SECONDS_BETWEEN_PRESS_AND_RELEASE)


def pointer_description(desktop_width: int, desktop_height: int) -> bytes:
    return device_description(
        "Jarvia pointer", largest_x=desktop_width - 1, largest_y=desktop_height - 1
    )


def device_description(name: str, largest_x: int, largest_y: int) -> bytes:
    """The `uinput_user_dev` structure: the name, the identity and the range of each axis."""
    largest = [0] * _AXIS_COUNT
    largest[_AXIS_X] = largest_x
    largest[_AXIS_Y] = largest_y
    nothing = [0] * _AXIS_COUNT
    vendor, product, version, force_feedback_effects = 0, 0, 1, 0
    identity = struct.pack(
        f"{_DEVICE_NAME_LENGTH}sHHHHI",
        name.encode(),
        _BUS_VIRTUAL,
        vendor,
        product,
        version,
        force_feedback_effects,
    )
    axes = [largest, nothing, nothing, nothing]  # largest, smallest, fuzz and flat of each axis
    return identity + b"".join(struct.pack(f"{_AXIS_COUNT}i", *values) for values in axes)


def report_bytes(events: list[Event]) -> bytes:
    """The events as `input_event` structures, closed by the event that ends a report."""
    seconds, microseconds = 0, 0  # the kernel fills in the time
    return b"".join(
        struct.pack("llHHi", seconds, microseconds, event_type, code, value)
        for event_type, code, value in [*events, (_EVENT_REPORT, 0, 0)]
    )

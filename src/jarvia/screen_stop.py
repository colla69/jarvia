"""The stop of the screen work, which `jarvia screen` and `jarvia browser` both respect.

`jarvia screen stop` leaves a file in the picture folder. While it is there, every action on the
screen or in the browser is refused, until `jarvia screen start` removes it.
"""

from pathlib import Path

from jarvia.helper import helper_folder
from jarvia.screen_control import ScreenError

PICTURE_FOLDER_NAME = "screen"
STOP_FILE_NAME = "stopped"
STOPPED_MESSAGE = (
    "The owner stopped the screen work. Do no more screen actions for this request, "
    "and say that you stopped."
)


def picture_folder() -> Path:
    return helper_folder() / PICTURE_FOLDER_NAME


def stop_file() -> Path:
    return picture_folder() / STOP_FILE_NAME


def refuse_when_stopped() -> None:
    if stop_file().exists():
        raise ScreenError(STOPPED_MESSAGE)

"""The screenshots that the owner pastes into the window, kept as files for the helper."""

import os
import secrets
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

# Only for the type: `jarvia run` cleans the folder before Qt loads, and its tests run without Qt.
if TYPE_CHECKING:
    from PySide6.QtGui import QImage

SCREENSHOTS_FOLDER_NAME = "screenshots"
SCREENSHOT_SUFFIX = ".png"
# A week is long enough to ask again about a picture, and short enough to keep the disk clean.
SCREENSHOT_KEEP_DAYS = 7
SECONDS_PER_DAY = 24 * 60 * 60
OWNER_ONLY_FILE_MODE = 0o600
TEXT_FOR_A_PICTURE_ALONE = "Look at this screenshot."


def save_screenshot(folder: Path, image: "QImage") -> Path:
    """Write `image` as a new PNG file in `folder`, which only the owner may read.

    Raise `OSError` when the picture cannot be written.

    Example:
        path = save_screenshot(Path("~/.jarvia/screenshots").expanduser(), image)
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / _unique_screenshot_name()
    # The file is made with the narrow mode, so no other user can read it for a moment.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, OWNER_ONLY_FILE_MODE)
    os.close(descriptor)
    if not image.save(str(path), "PNG"):
        path.unlink(missing_ok=True)
        raise OSError(f"could not write the screenshot {path}")
    return path


def remove_old_screenshots(folder: Path) -> None:
    """Delete the PNG files in `folder` that are older than a week."""
    if not folder.is_dir():
        return
    oldest_kept = time.time() - SCREENSHOT_KEEP_DAYS * SECONDS_PER_DAY
    for path in folder.glob(f"*{SCREENSHOT_SUFFIX}"):
        if path.stat().st_mtime < oldest_kept:
            path.unlink(missing_ok=True)


def with_screenshots(text: str, paths: Sequence[Path]) -> str:
    """The line to the helper: the text, then one line `[screenshot: PATH]` per picture."""
    if not paths:
        return text
    request = text if text.strip() else TEXT_FOR_A_PICTURE_ALONE
    return "\n".join([request] + [f"[screenshot: {path}]" for path in paths])


def _unique_screenshot_name() -> str:
    moment = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    return f"{moment}-{secrets.token_hex(3)}{SCREENSHOT_SUFFIX}"

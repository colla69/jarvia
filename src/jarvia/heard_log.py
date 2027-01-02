"""Writes down each line the microphone heard and what happened to it, in the helper folder.

Only the text is kept, never the sound. The file stays on this machine.
"""

import logging
import time
from collections.abc import Callable
from pathlib import Path

from jarvia.refusal_log import create_state_folder

PASSED_ON = "passed-on"
DROPPED_MUTED = "dropped-muted"
DROPPED_JARVIA_SPOKE = "dropped-jarvia-spoke"
DROPPED_EMPTY = "dropped-empty"
STOPPED_JARVIA = "stopped-jarvia"
# Above this size, only the newer half of the file is kept.
LARGEST_LOG_BYTES = 1_000_000

_LOG_NAME = "heard.log"
# The longest outcome and one space, so that the texts start in one column.
_OUTCOME_WIDTH = len(DROPPED_JARVIA_SPOKE) + 1

Clock = Callable[[], float]

logger = logging.getLogger(__name__)


class HeardLog:
    """Adds one line per heard utterance to `.jarvia/heard.log` in the helper folder.

    A failure to write is logged and ignored, so that the hearing goes on.

    Example:
        heard_log = HeardLog(helper_folder())
        heard_log.add(DROPPED_MUTED, "A line said while muted.")
    """

    def __init__(self, helper_folder: Path, clock: Clock = time.time) -> None:
        self._helper_folder = helper_folder
        self._clock = clock

    def add(self, outcome: str, text: str) -> None:
        try:
            self._append(outcome, text)
        except OSError:
            logger.exception("heard_line_not_logged")

    def _append(self, outcome: str, text: str) -> None:
        moment = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self._clock()))
        one_line = " ".join(text.split())
        log_path = create_state_folder(self._helper_folder) / _LOG_NAME
        with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
            log_file.write(f"{moment} {outcome:<{_OUTCOME_WIDTH}} {one_line}\n")
        if log_path.stat().st_size > LARGEST_LOG_BYTES:
            _keep_newer_half(log_path)


def _keep_newer_half(log_path: Path) -> None:
    content = log_path.read_bytes()
    newer_half = content[len(content) // 2 :]
    # The cut can fall inside a line, so the rest of that line goes too.
    first_line_end = newer_half.find(b"\n")
    log_path.write_bytes(newer_half[first_line_end + 1 :])

"""Keeps the ears going while the microphone is away, such as a headset that is switched off."""

import logging
import threading
from collections.abc import Callable, Iterator
from typing import Protocol

from jarvia.phrases import varied
from jarvia.voice.audio_source import AudioSourceError, Sound

RETRY_SECONDS = 5.0
HEARING_LOST_NOTE = (
    "I cannot hear you, so type to me. I keep trying, and I hear you again "
    "when the microphone is there: {problem}"
)
HEARING_BACK_NOTES = (
    "I hear you again.",
    "I can hear you again.",
    "Your microphone is there again.",
)

logger = logging.getLogger(__name__)


class ClosableSource(Protocol):
    def frames(self) -> Iterator[Sound]: ...

    def close(self) -> None: ...


class PatientSource:
    """Gives the frames of a source, and opens it again every few seconds while it fails.

    `report` gets one line when the source fails, and one when its sound is back. After
    `close`, the frames end.

    Example:
        source = PatientSource(Microphone("Example Buds"), window.report_note)
        for frame in source.frames():
            ...
        source.close()  # from another thread
    """

    def __init__(
        self,
        source: ClosableSource,
        report: Callable[[str], None],
        retry_seconds: float = RETRY_SECONDS,
    ) -> None:
        self._source = source
        self._report = report
        self._retry_seconds = retry_seconds
        self._closed = threading.Event()

    def close(self) -> None:
        """Can be called from any thread."""
        self._closed.set()
        self._source.close()

    def frames(self) -> Iterator[Sound]:
        is_lost = False
        while not self._closed.is_set():
            try:
                for frame in self._source.frames():
                    if is_lost:
                        is_lost = False
                        logger.warning("microphone_back")
                        self._report(varied(HEARING_BACK_NOTES))
                    yield frame
                # The source ended without an error: it was closed, or it has no more sound.
                return
            except AudioSourceError as error:
                if not is_lost:
                    is_lost = True
                    logger.warning("microphone_lost: %s", error)
                    self._report(HEARING_LOST_NOTE.format(problem=error))
            self._closed.wait(self._retry_seconds)

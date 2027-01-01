"""Says when the microphone sends only silence, such as a headset whose earbud is out."""

import logging
from collections.abc import Callable, Iterator

from jarvia.phrases import varied
from jarvia.voice.audio_source import Sound
from jarvia.voice.patient_source import ClosableSource

SILENT_SECONDS = 10.0
MICROPHONE_SILENT_LINE = (
    "Your microphone sends only silence. If it is a headset, check that the earbud with "
    "the microphone is in your ear and not muted."
)
MICROPHONE_SOUND_BACK_LINES = (
    "I hear your microphone again.",
    "Your microphone sends sound again.",
    "Sound from your microphone again. Much better.",
)

logger = logging.getLogger(__name__)


class SilenceWatch:
    """Gives the frames of a source unchanged, and reports when they hold only zeros.

    A working microphone always sends some noise, even in a quiet room. So only samples that
    are exactly 0 count as silence. `report` gets one line after `silent_seconds` of such
    frames in a row, and one line at the first sound after that. The time comes from the
    count of samples and `sample_rate`, never from a clock.

    Example:
        source = SilenceWatch(Microphone("Example Buds"), headset.say, SAMPLE_RATE)
        for frame in source.frames():
            ...
        source.close()  # from another thread
    """

    def __init__(
        self,
        source: ClosableSource,
        report: Callable[[str], None],
        sample_rate: int,
        silent_seconds: float = SILENT_SECONDS,
    ) -> None:
        self._source = source
        self._report = report
        self._silent_samples_to_report = silent_seconds * sample_rate

    def close(self) -> None:
        self._source.close()

    def frames(self) -> Iterator[Sound]:
        silent_samples = 0
        silence_was_reported = False
        for frame in self._source.frames():
            if frame.any():
                silent_samples = 0
                if silence_was_reported:
                    silence_was_reported = False
                    logger.warning("microphone_sound_back")
                    self._report(varied(MICROPHONE_SOUND_BACK_LINES))
            else:
                silent_samples += len(frame)
                if not silence_was_reported and silent_samples >= self._silent_samples_to_report:
                    silence_was_reported = True
                    logger.warning("microphone_silent")
                    self._report(MICROPHONE_SILENT_LINE)
            yield frame

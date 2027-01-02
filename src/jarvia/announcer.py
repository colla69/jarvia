"""Speaks up unasked, for example when a background job has finished."""

import logging
import threading

from jarvia.mood import split_mood, without_moods
from jarvia.ports import NoticeSource, Speaker
from jarvia.sentences import split_into_sentences

STOP_TIMEOUT_SECONDS = 2
# How long the thread waits for a notice or for the lock before it looks whether it must stop.
_CHECK_INTERVAL_SECONDS = 0.2

logger = logging.getLogger(__name__)


class Announcer:
    """Speaks each notice of a source in a thread of its own, while nobody else speaks.

    Whoever else uses the speaker holds `speaking` for as long as it must not be interrupted.
    """

    def __init__(self, source: NoticeSource, speaker: Speaker, speaking: threading.Lock) -> None:
        self._source = source
        self._speaker = speaker
        self._speaking = speaking
        self._must_stop = threading.Event()
        self._thread = threading.Thread(target=self._announce, name="announcer", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._must_stop.set()
        self._thread.join(STOP_TIMEOUT_SECONDS)

    def _announce(self) -> None:
        while not self._must_stop.is_set():
            notice = self._source.next_notice(_CHECK_INTERVAL_SECONDS)
            if notice is not None:
                self._speak_when_free(notice)

    def _speak_when_free(self, notice: str) -> None:
        while not self._speaking.acquire(timeout=_CHECK_INTERVAL_SECONDS):
            if self._must_stop.is_set():
                return
        try:
            if not self._must_stop.is_set():
                self._say_in_moods(notice)
        except Exception:
            # The notice stays out of the log, because it can hold private text.
            logger.exception("announcement_failed")
        finally:
            self._speaking.release()

    def _say_in_moods(self, notice: str) -> None:
        """Say a notice without marks. The helper writes some notices, and may mark a mood.

        A notice without a mark is said in one piece, as it was written.
        """
        if without_moods(notice) == notice:
            self._speaker.say(notice)
            return
        for marked_sentence in split_into_sentences([notice]):
            mood, sentence = split_mood(marked_sentence)
            if sentence.strip():
                self._speaker.say(without_moods(sentence), mood)

"""The voice of `jarvia run`: the microphone and the mouth beside the text window.

This module loads only when `voice.enabled` is true, so that Jarvia without a voice imports
no part of the voice.
"""

import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Protocol

from jarvia.config import Config
from jarvia.ports import Listener, Speaker
from jarvia.voice.audio_source import AudioSourceError
from jarvia.voice.transcriber import TranscriberError

# Said alone while Jarvia speaks, these words cut the speech off.
STOP_WORDS = frozenset({"stop", "quiet"})
VOICE_FAILED_NOTE = "The voice does not work, so I go on with text only: {problem}"
HEARING_FAILED_NOTE = "I cannot hear you, so type to me. I still speak: {problem}"
SPEAKING_FAILED_NOTE = "I cannot speak, so read my answers. I still hear you: {problem}"

logger = logging.getLogger(__name__)


class HeadsetWindow(Listener, Speaker, Protocol):
    """What the headset needs from the window. Each method can be called from any thread."""

    def report_brain_failure(self) -> None: ...

    def hear(self, text: str) -> None:
        """Show the line, and hand it to the conversation as if the owner had typed it."""
        ...

    def report_note(self, text: str) -> None: ...

    def report_listening_started(self) -> None: ...

    def report_listening_ended(self) -> None: ...

    def report_heard_so_far(self, text: str) -> None:
        """Show what the owner has said so far, while they still speak."""
        ...


class Mouth(Protocol):
    def say(self, text: str) -> None: ...

    def stop(self) -> None: ...


class HeardListener(Protocol):
    def next_utterance(self) -> str | None: ...


class VoiceParts(Protocol):
    """The parts that started. A missing part is `None`, and its problem says why."""

    @property
    def listener(self) -> HeardListener | None: ...

    @property
    def mouth(self) -> Mouth | None: ...

    @property
    def listener_problem(self) -> str | None: ...

    @property
    def mouth_problem(self) -> str | None: ...


# Gets the function for lines about fetched models, then the two for the listening state,
# then the one for the text that was heard so far.
BuildVoiceParts = Callable[
    [Callable[[str], None], Callable[[], None], Callable[[], None], Callable[[str], None]],
    VoiceParts,
]


def start_headset(config: Config, window: HeadsetWindow) -> "Headset":
    """Start the voice in the background, and return the listener and speaker of `jarvia run`."""

    def build_real_parts(
        announce: Callable[[str], None],
        on_utterance_started: Callable[[], None],
        on_utterance_ended: Callable[[], None],
        on_heard_so_far: Callable[[str], None],
    ) -> VoiceParts:
        from jarvia.voice.voice_parts import build_voice_parts

        return build_voice_parts(
            config,
            announce,
            on_utterance_started=on_utterance_started,
            on_utterance_ended=on_utterance_ended,
            on_heard_so_far=on_heard_so_far,
        )

    headset = Headset(window, build_real_parts)
    headset.start()
    return headset


class Headset:
    """Listens and speaks for the conversation: through the window, and also by voice.

    A thread builds the voice parts, which can take minutes when a model is fetched. Until
    then the headset is only the window. Speaking and hearing are independent: when one of
    them cannot start or stops, the window gets a note, and the other one goes on.

    Each heard line goes to the window, which hands it to the conversation. While Jarvia
    speaks, what the microphone hears is dropped, so that Jarvia does not hear itself. Only
    "stop" or "quiet" alone cut the speech off. When the conversation was answering, the rest
    of that answer is then only shown. When it was waiting, such as during a book, the word
    goes on to it, so that the reader stops too.

    Example:
        headset = Headset(window, build_parts)
        headset.start()
        text = headset.next_utterance()  # in the conversation thread
        headset.say("It is done.")
    """

    def __init__(
        self,
        window: HeadsetWindow,
        build_parts: BuildVoiceParts,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._window = window
        self._build_parts = build_parts
        self._clock = clock
        self._mouth: Mouth | None = None
        self._is_speaking = False
        self._last_speech_ended_at = -float("inf")
        self._utterance_started_at = -float("inf")
        self._conversation_waits = False
        self._rest_of_answer_is_silent = False
        self._thread = threading.Thread(target=self._listen, name="headset", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    def next_utterance(self) -> str | None:
        self._conversation_waits = True
        self._rest_of_answer_is_silent = False
        try:
            return self._window.next_utterance()
        finally:
            self._conversation_waits = False

    def say(self, text: str) -> None:
        self._window.say(text)
        mouth = self._mouth
        if mouth is None or self._rest_of_answer_is_silent:
            return
        self._is_speaking = True
        try:
            mouth.say(text)
        except Exception as error:
            logger.exception("mouth_failed")
            self._mouth = None
            self._window.report_note(SPEAKING_FAILED_NOTE.format(problem=error))
        finally:
            self._is_speaking = False
            self._last_speech_ended_at = self._clock()

    def report_brain_failure(self) -> None:
        self._window.report_brain_failure()

    def _listen(self) -> None:
        announced = False

        def announce(line: str) -> None:
            nonlocal announced
            announced = True
            self._window.report_note(line)

        try:
            parts = self._build_parts(
                announce, self._utterance_started, self._utterance_ended, self._heard_so_far
            )
        except Exception as error:
            # Any problem of the voice leaves Jarvia with text, which still works.
            logger.exception("voice_did_not_start")
            self._window.report_note(VOICE_FAILED_NOTE.format(problem=error))
            return
        if announced:
            self._window.report_note("")
        self._mouth = parts.mouth
        if parts.mouth is None:
            self._window.report_note(SPEAKING_FAILED_NOTE.format(problem=parts.mouth_problem))
        listener = parts.listener
        if listener is None:
            self._window.report_note(HEARING_FAILED_NOTE.format(problem=parts.listener_problem))
            return
        try:
            while (text := listener.next_utterance()) is not None:
                self._pass_on(text)
        except (AudioSourceError, TranscriberError) as error:
            logger.exception("hearing_stopped")
            self._window.report_note(HEARING_FAILED_NOTE.format(problem=error))
        finally:
            self._window.report_listening_ended()

    def _utterance_started(self) -> None:
        self._utterance_started_at = self._clock()
        self._window.report_listening_started()

    def _utterance_ended(self) -> None:
        self._window.report_listening_ended()

    def _heard_so_far(self, text: str) -> None:
        if not self._spoke_during_the_utterance():
            self._window.report_heard_so_far(text)

    def _pass_on(self, text: str) -> None:
        if not self._spoke_during_the_utterance():
            self._window.hear(text)
            return
        # A partial line may already be on screen from before Jarvia spoke.
        self._window.report_heard_so_far("")
        if not _is_stop_word(text):
            return
        self._cut_off()
        if self._conversation_waits:
            self._window.hear(text)

    def _spoke_during_the_utterance(self) -> bool:
        return self._is_speaking or self._last_speech_ended_at > self._utterance_started_at

    def _cut_off(self) -> None:
        mouth = self._mouth
        if mouth is None:
            return
        if not self._conversation_waits:
            self._rest_of_answer_is_silent = True
        mouth.stop()


def _is_stop_word(text: str) -> bool:
    return re.sub(r"[^\w\s]", "", text).strip().lower() in STOP_WORDS

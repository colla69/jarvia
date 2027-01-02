"""The voice of `jarvia run`: the microphone and the mouth beside the text window.

This module loads only when `voice.enabled` is true, so that Jarvia without a voice imports
no part of the voice.
"""

import logging
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from jarvia.config import Config
from jarvia.desk.settings_watch import SettingsWatcher
from jarvia.heard_log import (
    DROPPED_EMPTY,
    DROPPED_JARVIA_SPOKE,
    DROPPED_MUTED,
    PASSED_ON,
    STOPPED_JARVIA,
)
from jarvia.mood import Mood
from jarvia.phrases import varied
from jarvia.ports import Listener, Speaker
from jarvia.settings.ears import EarsConfig
from jarvia.settings.hearing import INTERRUPT_BY_SPEECH, HearingConfig
from jarvia.settings.mouth import MouthConfig
from jarvia.voice.audio_source import AudioSourceError
from jarvia.voice.transcriber import TranscriberError

# With `interrupt = "stop word"`, these words said alone while Jarvia speaks cut it off.
STOP_WORDS = frozenset({"stop", "quiet"})
# With `interrupt = "speech"`, Jarvia waits this long at most for the owner to end a sentence
# before it speaks.
WAIT_FOR_THE_OWNER_SECONDS = 10.0
VOICE_FAILED_NOTE = "The voice does not work, so I go on with text only: {problem}"
HEARING_FAILED_NOTE = "I cannot hear you, so type to me. I still speak: {problem}"
SPEAKING_FAILED_NOTE = "I cannot speak, so read my answers. I still hear you: {problem}"
# While speaking still fails, the note comes again after this long, because another note
# may have replaced it.
SPEAKING_NOTE_AGAIN_SECONDS = 60.0
SPEAKING_BACK_NOTES = (
    "I can speak again.",
    "My voice is back.",
    "You can hear me again.",
)
NEW_SOUND_SETTINGS_NOTES = (
    "I use the new sound settings.",
    "The new sound settings are on.",
    "New sound settings, now in use.",
)
SETTINGS_PROBLEM_NOTE = "The settings file has a problem, so I keep the old settings: {problem}"
# Only these sections of the settings reach a running headset. The others need a restart.
SOUND_SECTIONS = (EarsConfig, HearingConfig, MouthConfig)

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

    def report_speaking_started(self) -> None:
        """Jarvia's voice is heard now."""
        ...

    def report_speaking_ended(self) -> None: ...

    def report_heard_so_far(self, text: str) -> None:
        """Show what the owner has said so far, while they still speak."""
        ...

    def report_sound_level(self, level: float) -> None:
        """Show how loud the microphone is, from 0.0 to 1.0."""
        ...

    def show_mute_buttons(
        self,
        mute_voice: Callable[[], None],
        unmute_voice: Callable[[], None],
        mute_listening: Callable[[], None],
        unmute_listening: Callable[[], None],
    ) -> None:
        """Show the two mute buttons, and call these when the owner presses them."""
        ...


class Mouth(Protocol):
    def say(
        self,
        text: str,
        mood: Mood,
        on_sound_started: Callable[[], None],
        on_sound_ended: Callable[[], None],
    ) -> None:
        """Speak the text in the mood. Call `on_sound_started` when its first sound plays, and
        after it `on_sound_ended` when the text has ended, was stopped or failed."""
        ...

    def prepare(self, text: str, mood: Mood) -> None:
        """Start to make the sound of a text that `say` gets later, and return at once."""
        ...

    def forget_prepared(self) -> None: ...

    def stop(self) -> None:
        """End the text spoken now, and forget the prepared ones."""
        ...


class HeardListener(Protocol):
    def next_utterance(self) -> str | None:
        """The text of the next utterance, empty when nothing was understood."""
        ...

    def stop(self) -> None:
        """Make `next_utterance` return None soon. Can be called from any thread."""
        ...


class HeardLog(Protocol):
    """Writes down what happened to each heard line. It never raises."""

    def add(self, outcome: str, text: str) -> None: ...


class _NoHeardLog:
    def add(self, outcome: str, text: str) -> None:
        pass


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


# Gets the settings, then the function for lines about fetched models, then the two for the
# listening state, then the one for the text that was heard so far, then the one for the
# loudness of the microphone, then the one for a line about a microphone that sends only
# silence, then the one for speech that has lasted long enough to stop Jarvia.
BuildVoiceParts = Callable[
    [
        Config,
        Callable[[str], None],
        Callable[[], None],
        Callable[[], None],
        Callable[[str], None],
        Callable[[float], None],
        Callable[[str], None],
        Callable[[], None],
    ],
    VoiceParts,
]


def start_headset(
    config: Config,
    config_path: Path,
    window: HeadsetWindow,
    heard_log: HeardLog,
    start_line: str | None = None,
) -> "Headset":
    """Start the voice in the background, and return the listener and speaker of `jarvia run`.

    A changed settings file reaches the voice within a few seconds. With a `start_line`, the
    headset says it once, when the voice parts are built for the first time.
    """

    def build_real_parts(
        config_to_build_from: Config,
        announce: Callable[[str], None],
        on_utterance_started: Callable[[], None],
        on_utterance_ended: Callable[[], None],
        on_heard_so_far: Callable[[str], None],
        on_sound_level: Callable[[float], None],
        on_microphone_line: Callable[[str], None],
        on_speech_lasted: Callable[[], None],
    ) -> VoiceParts:
        from jarvia.voice.voice_parts import build_voice_parts

        return build_voice_parts(
            config_to_build_from,
            announce,
            on_utterance_started=on_utterance_started,
            on_utterance_ended=on_utterance_ended,
            on_heard_so_far=on_heard_so_far,
            on_sound_level=on_sound_level,
            on_microphone_line=on_microphone_line,
            on_speech_lasted=on_speech_lasted,
        )

    def report_settings_problem(problem: str) -> None:
        window.report_note(SETTINGS_PROBLEM_NOTE.format(problem=problem))

    headset = Headset(config, window, build_real_parts, start_line=start_line, heard_log=heard_log)
    window.show_mute_buttons(
        headset.mute_voice,
        headset.unmute_voice,
        headset.mute_listening,
        headset.unmute_listening,
    )
    headset.start()
    SettingsWatcher(config_path, headset.use_config, report_settings_problem).start()
    return headset


class Headset:
    """Listens and speaks for the conversation: through the window, and also by voice.

    A thread builds the voice parts, which can take minutes when a model is fetched. Until
    then the headset is only the window. Speaking and hearing are independent: when one of
    them cannot start or stops, the window gets a note, and the other one goes on. A sentence
    that cannot be spoken is only shown, and the next sentence tries the mouth again.

    Each heard line goes to the window, which hands it to the conversation. The setting
    `hearing.interrupt` decides how the owner stops Jarvia while it speaks:

    - With "speech", speech of the owner that lasts long enough cuts Jarvia off, and the line
      goes on like any other. A shorter sound while Jarvia speaks is dropped. While the owner
      speaks, Jarvia waits with its next sentence until the utterance ends, at most
      `WAIT_FOR_THE_OWNER_SECONDS`.
    - With "stop word", what the microphone hears while Jarvia speaks is dropped, so that
      Jarvia does not hear itself through a loudspeaker. Only "stop" or "quiet" alone cut the
      speech off. The word goes on only when the conversation was waiting, such as during a
      book, so that the reader stops too.

    When the conversation was answering, the rest of that answer is only shown after a cut.

    New sound settings through `use_config` stop the listener. The thread then builds the
    parts again from them, and listens again.

    `mute_voice` makes the headset speak nothing and only show each answer. `mute_listening`
    drops all that the microphone hears, also "stop" and "quiet". The microphone stays open.
    Neither mute survives a restart.

    Each finished utterance goes to the `heard_log` with what happened to it: passed on,
    dropped, or the stop of Jarvia's voice.

    A `start_line` is said once, after the first build of the parts, with a mouth or without
    one, and before the first heard line is passed on. A later build does not say it again.

    Example:
        headset = Headset(config, window, build_parts)
        headset.start()
        text = headset.next_utterance()  # in the conversation thread
        headset.say("It is done.")
        headset.use_config(new_config)  # from any thread
    """

    def __init__(
        self,
        config: Config,
        window: HeadsetWindow,
        build_parts: BuildVoiceParts,
        clock: Callable[[], float] = time.monotonic,
        start_line: str | None = None,
        heard_log: HeardLog | None = None,
    ) -> None:
        self._window = window
        self._heard_log = heard_log or _NoHeardLog()
        # Only the thread `headset` reads and clears it, after the first build.
        self._start_line_to_say = start_line
        self._build_parts = build_parts
        self._clock = clock
        # Guards the four fields below, which `use_config` and the thread `headset` share.
        self._parts_lock = threading.Lock()
        self._newest_config = config
        self._config_waits = True
        self._listener: HeardListener | None = None
        self._thread_runs = False
        self._tried_a_build = False
        self._mouth: Mouth | None = None
        self._speaking_mouth: Mouth | None = None
        # The conversation and the microphone both speak. One mouth says one text at a time.
        self._speech_lock = threading.Lock()
        # True from a sentence that could not be spoken until one that could.
        self._speaking_fails = False
        self._speaking_failed_note_shown_at = -float("inf")
        self._last_speech_ended_at = -float("inf")
        self._utterance_started_at = -float("inf")
        self._conversation_waits = False
        self._rest_of_answer_is_silent = False
        # Set by the owner's mute buttons, from the Qt main thread.
        self._voice_is_muted = False
        self._listening_is_muted = False
        # True when listening was muted at any time during the utterance that is heard now.
        self._utterance_is_muted = False
        # Taken from the settings at each build of the parts.
        self._interrupts_by_speech = True
        # True once the speech of the utterance that is heard now lasted long enough.
        self._utterance_lasted = False
        # Clear while an utterance of the owner is heard, with `interrupt = "speech"`.
        self._owner_is_silent = threading.Event()
        self._owner_is_silent.set()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with self._parts_lock:
            self._start_thread()

    def join(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def use_config(self, new_config: Config) -> None:
        """Use new sound settings. Other sections need a restart. Can be called from any thread.

        A sentence that is spoken now ends on the old mouth; the next one uses the new mouth.
        """
        with self._parts_lock:
            if _sound_sections(new_config) == _sound_sections(self._newest_config):
                return
            self._newest_config = new_config
            self._config_waits = True
            listener = self._listener
            if not self._thread_runs:
                # The last parts did not build, or hearing stopped: build them again now.
                self._start_thread()
                return
        if listener is not None:
            listener.stop()

    def mute_voice(self) -> None:
        """Speak nothing until `unmute_voice`, and stop the sentence spoken now. Any thread."""
        self._voice_is_muted = True
        mouth = self._speaking_mouth
        if mouth is not None:
            mouth.stop()
        self._forget_prepared()

    def unmute_voice(self) -> None:
        """Speak again, from the next sentence on. Can be called from any thread."""
        self._voice_is_muted = False

    def mute_listening(self) -> None:
        """Drop all that the microphone hears until `unmute_listening`. Any thread."""
        self._listening_is_muted = True
        self._utterance_is_muted = True
        self._window.report_heard_so_far("")
        self._window.report_listening_ended()

    def unmute_listening(self) -> None:
        """Pass on what the microphone hears again. Can be called from any thread."""
        self._listening_is_muted = False

    def next_utterance(self) -> str | None:
        self._conversation_waits = True
        self._rest_of_answer_is_silent = False
        try:
            return self._window.next_utterance()
        finally:
            self._conversation_waits = False

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """Can be called from any thread. A second text waits until the first one is spoken.

        The text shows at once. The mouth waits while the owner speaks, and speaks in the mood.
        """
        with self._speech_lock:
            self._window.say(text)
            if not self._can_speak():
                return
            if self._interrupts_by_speech:
                self._owner_is_silent.wait(WAIT_FOR_THE_OWNER_SECONDS)
            # A mute or the owner's speech may have come during the wait.
            if self._can_speak():
                self._speak(text, mood)

    def prepare(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        """Let the mouth start on a text that `say` gets later. Can be called from any thread.

        Nothing shows. While the voice is muted, the mouth is missing or the owner cut the
        answer off, nothing is prepared.
        """
        mouth = self._mouth
        if mouth is None or not self._can_speak():
            return
        mouth.prepare(text, mood)
        # A cut or a mute in another thread may have forgotten the prepared texts just before
        # this one was added. Both set their flag before they forget, so a second look catches it.
        if not self._can_speak():
            mouth.forget_prepared()

    def _forget_prepared(self) -> None:
        mouth = self._mouth
        if mouth is not None:
            mouth.forget_prepared()

    def _say_microphone_line(self, text: str) -> None:
        """Like `say`, without the wait for the owner.

        It runs in the thread that records the owner, so the utterance cannot end meanwhile.
        """
        with self._speech_lock:
            self._window.say(text)
            if self._can_speak():
                self._speak(text, Mood.PLAIN)

    def _can_speak(self) -> bool:
        if self._mouth is None:
            return False
        return not (self._rest_of_answer_is_silent or self._voice_is_muted)

    def _speak(self, text: str, mood: Mood) -> None:
        mouth = self._mouth
        if mouth is None:
            return
        # New sound settings can bring a new mouth while this one speaks. A stop word must
        # still reach this one.
        self._speaking_mouth = mouth
        try:
            mouth.say(
                text,
                mood,
                on_sound_started=self._window.report_speaking_started,
                on_sound_ended=self._window.report_speaking_ended,
            )
        except Exception as error:
            # The mouth stays, so that the next sentence tries again: a headset that was
            # switched off may be back by then.
            self._report_speaking_failed(error)
        else:
            self._report_speaking_works()
        finally:
            self._speaking_mouth = None
            self._last_speech_ended_at = self._clock()

    def _report_speaking_failed(self, error: Exception) -> None:
        """Log each failure. Show the note at the first one, and then at most once a minute."""
        now = self._clock()
        if not self._speaking_fails:
            self._speaking_fails = True
            logger.exception("mouth_failed")
        else:
            logger.warning("mouth_failed_again: %s", error)
            if now - self._speaking_failed_note_shown_at < SPEAKING_NOTE_AGAIN_SECONDS:
                return
        self._speaking_failed_note_shown_at = now
        self._window.report_note(SPEAKING_FAILED_NOTE.format(problem=error))

    def _report_speaking_works(self) -> None:
        if not self._speaking_fails:
            return
        self._speaking_fails = False
        logger.warning("mouth_back")
        self._window.report_note(varied(SPEAKING_BACK_NOTES))

    def report_brain_failure(self) -> None:
        self._window.report_brain_failure()

    def _start_thread(self) -> None:
        """Call with `_parts_lock` held."""
        self._thread_runs = True
        self._thread = threading.Thread(target=self._listen, name="headset", daemon=True)
        self._thread.start()

    def _listen(self) -> None:
        while (config := self._take_waiting_config()) is not None:
            listener = self._build_and_take_parts(config)
            self._say_the_start_line_once()
            if listener is not None:
                self._hear_until_the_listener_ends(listener)

    def _say_the_start_line_once(self) -> None:
        start_line = self._start_line_to_say
        if start_line is None:
            return
        self._start_line_to_say = None
        self.say(start_line)

    def _take_waiting_config(self) -> Config | None:
        """The settings to build from next, or `None` when none wait: the thread ends then."""
        with self._parts_lock:
            if not self._config_waits:
                self._thread_runs = False
                return None
            self._config_waits = False
            return self._newest_config

    def _build_and_take_parts(self, config: Config) -> HeardListener | None:
        """Build the parts, and take the new mouth. Return the listener to hear with, if any."""
        is_a_change = self._tried_a_build
        self._tried_a_build = True
        self._interrupts_by_speech = config.section(HearingConfig).interrupt == INTERRUPT_BY_SPEECH
        announced = False

        def announce(line: str) -> None:
            nonlocal announced
            announced = True
            self._window.report_note(line)

        try:
            parts = self._build_parts(
                config,
                announce,
                self._utterance_started,
                self._utterance_ended,
                self._heard_so_far,
                self._sound_level,
                # Spoken from the thread of the microphone, which sends no sound at that moment.
                self._say_microphone_line,
                self._speech_lasted,
            )
        except Exception as error:
            # Any problem of the voice leaves Jarvia with text, which still works.
            logger.exception("voice_did_not_start")
            self._forget_prepared()
            self._mouth = None
            self._window.report_note(VOICE_FAILED_NOTE.format(problem=error))
            return None
        if announced:
            self._window.report_note("")
        # What the old mouth prepared was made with the old sound settings.
        self._forget_prepared()
        self._mouth = parts.mouth
        if is_a_change:
            self._window.report_note(varied(NEW_SOUND_SETTINGS_NOTES))
        if parts.mouth is None:
            self._window.report_note(SPEAKING_FAILED_NOTE.format(problem=parts.mouth_problem))
        listener = parts.listener
        if listener is None:
            self._window.report_note(HEARING_FAILED_NOTE.format(problem=parts.listener_problem))
            return None
        with self._parts_lock:
            if self._config_waits:
                # Newer settings came while these parts were built.
                listener.stop()
                return None
            self._listener = listener
        return listener

    def _hear_until_the_listener_ends(self, listener: HeardListener) -> None:
        try:
            while (text := listener.next_utterance()) is not None:
                self._pass_on(text)
        except (AudioSourceError, TranscriberError) as error:
            logger.exception("hearing_stopped")
            self._window.report_note(HEARING_FAILED_NOTE.format(problem=error))
        finally:
            with self._parts_lock:
                self._listener = None
            self._owner_is_silent.set()
            self._window.report_listening_ended()

    def _utterance_started(self) -> None:
        self._utterance_started_at = self._clock()
        self._utterance_lasted = False
        self._utterance_is_muted = self._listening_is_muted
        if self._utterance_is_muted:
            return
        self._window.report_listening_started()
        if self._interrupts_by_speech:
            self._owner_is_silent.clear()

    def _utterance_ended(self) -> None:
        self._owner_is_silent.set()
        self._window.report_listening_ended()

    def _speech_lasted(self) -> None:
        """The owner has spoken long enough to be no cough: with "speech", Jarvia stops."""
        if self._utterance_is_muted or not self._interrupts_by_speech:
            return
        self._utterance_lasted = True
        # A sentence that only waits for the owner is no interruption: it is spoken after the line.
        if self._spoke_during_the_utterance():
            self._cut_off()

    def _heard_so_far(self, text: str) -> None:
        if not self._utterance_is_muted and self._utterance_is_the_owners():
            self._window.report_heard_so_far(text)

    def _sound_level(self, level: float) -> None:
        if not self._listening_is_muted:
            self._window.report_sound_level(level)

    def _pass_on(self, text: str) -> None:
        if not text:
            self._heard_log.add(DROPPED_EMPTY, text)
            return
        # A line begun while muted may hold words of a talk with somebody else.
        if self._utterance_is_muted:
            self._heard_log.add(DROPPED_MUTED, text)
            return
        if self._utterance_is_the_owners():
            self._heard_log.add(PASSED_ON, text)
            self._window.hear(text)
            return
        # A partial line may already be on screen from before Jarvia spoke.
        self._window.report_heard_so_far("")
        if self._interrupts_by_speech or not _is_stop_word(text):
            self._heard_log.add(DROPPED_JARVIA_SPOKE, text)
            return
        self._heard_log.add(STOPPED_JARVIA, text)
        self._cut_off()
        if self._conversation_waits:
            self._window.hear(text)

    def _utterance_is_the_owners(self) -> bool:
        """False when the utterance may be Jarvia's own voice, or a cough while it spoke."""
        if self._interrupts_by_speech and self._utterance_lasted:
            return True
        return not self._spoke_during_the_utterance()

    def _spoke_during_the_utterance(self) -> bool:
        is_speaking = self._speaking_mouth is not None
        return is_speaking or self._last_speech_ended_at > self._utterance_started_at

    def _cut_off(self) -> None:
        mouth = self._speaking_mouth or self._mouth
        if mouth is None:
            return
        if not self._conversation_waits:
            self._rest_of_answer_is_silent = True
        mouth.stop()
        # New sound settings may have brought a mouth beside the one that was cut off.
        self._forget_prepared()


def _sound_sections(config: Config) -> tuple[object, ...]:
    return tuple(config.section(section_type) for section_type in SOUND_SECTIONS)


def _is_stop_word(text: str) -> bool:
    return re.sub(r"[^\w\s]", "", text).strip().lower() in STOP_WORDS

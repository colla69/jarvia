import logging
import queue
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from fakes import FakeBrain
from jarvia.config import Config, load_config
from jarvia.conversation import run_conversation
from jarvia.desk.headset import (
    NEW_SOUND_SETTINGS_NOTES,
    SPEAKING_BACK_NOTES,
    SPEAKING_NOTE_AGAIN_SECONDS,
    Headset,
)
from jarvia.mood import Mood
from jarvia.settings.brain import BrainConfig
from jarvia.settings.ears import EarsConfig
from jarvia.settings.hearing import HearingConfig
from jarvia.settings.mouth import MouthConfig
from jarvia.voice.audio_source import AudioSourceError
from jarvia.voice.transcriber import TranscriberError

WAIT_SECONDS = 5
# A missing file gives the default of every setting.
DEFAULT_CONFIG = load_config(Path(__file__).parent / "no-settings-here.toml")


def changed_config(config, section_type, **changes):
    """The same settings, with some values of one section changed."""
    changed_section = replace(config.section(section_type), **changes)
    return Config({**config.sections, section_type: changed_section})


STOP_WORD_CONFIG = changed_config(DEFAULT_CONFIG, HearingConfig, interrupt="stop word")


class FakeHeadsetWindow:
    """The window as the headset sees it. A heard line waits for the conversation."""

    def __init__(self):
        self.spoken = []
        self.heard = []
        self.notes = []
        self.listening = []
        self.speaking = []
        self.heard_so_far = []
        self.sound_levels = []
        self.awaited = threading.Event()
        self._lines = queue.Queue()

    def next_utterance(self):
        self.awaited.set()
        return self._lines.get(timeout=WAIT_SECONDS)

    def say(self, text, mood=None):
        self.spoken.append(text)

    def hear(self, text):
        self.heard.append(text)
        self._lines.put(text)

    def end_conversation(self):
        self._lines.put(None)

    def report_note(self, text):
        self.notes.append(text)

    def report_listening_started(self):
        self.listening.append("started")

    def report_listening_ended(self):
        self.listening.append("ended")

    def report_speaking_started(self):
        self.speaking.append("started")

    def report_speaking_ended(self):
        self.speaking.append("ended")

    def report_heard_so_far(self, text):
        self.heard_so_far.append(text)

    def report_sound_level(self, level):
        self.sound_levels.append(level)

    def report_brain_failure(self):
        pass

    def show_mute_buttons(self, mute_voice, unmute_voice, mute_listening, unmute_listening):
        pass


class FakeEars:
    """Hears what a test hands it. Each utterance starts and ends when it is taken."""

    def __init__(self):
        self.on_started = None
        self.on_ended = None
        self.on_heard_so_far = lambda text: None
        self.on_sound_level = lambda level: None
        self.on_microphone_line = lambda line: None
        self.on_speech_lasted = lambda: None
        self.stop_calls = 0
        self._items = queue.Queue()

    def hear(self, text):
        """An utterance of short sounds: its speech never lasts long enough to stop Jarvia."""
        self._items.put(text)

    def hear_lasting_speech(self, text):
        """An utterance whose speech lasts long enough to stop Jarvia."""
        self.hear_in_parts(text, text, between=lambda: self.on_speech_lasted())

    def hear_in_parts(self, partial, whole, between):
        """Shows `partial` first, runs `between`, then hears `whole` as the utterance."""
        self._items.put(SimpleNamespace(partial=partial, whole=whole, between=between))

    def run_between_utterances(self, action):
        """Runs `action` in the thread of the listener, after the utterances handed in before."""
        self._items.put(action)

    def fail(self, error):
        self._items.put(error)

    def end(self):
        self._items.put(None)

    def stop(self):
        self.stop_calls += 1
        self.end()

    def next_utterance(self):
        item = self._items.get(timeout=WAIT_SECONDS)
        while callable(item):
            item()
            item = self._items.get(timeout=WAIT_SECONDS)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, SimpleNamespace):
            self.on_started()
            self.on_heard_so_far(item.partial)
            item.between()
            self.on_heard_so_far(item.whole)
            self.on_ended()
            return item.whole
        if item is not None:
            self.on_started()
            self.on_heard_so_far(item)
            self.on_ended()
        return item


class FakeMouth:
    """Notes what it says. With `blocks`, each text lasts until `stop` is called.

    Like the real mouth, it reports the start of its sound, and its end once the text ends.
    """

    def __init__(self, blocks=False):
        self.spoken = []
        self.moods = []
        self.stop_calls = 0
        self.prepared = []
        self.forget_calls = 0
        self.speaking = threading.Event()
        self._blocks = blocks
        self._stopped = threading.Event()

    def say(self, text, mood=None, on_sound_started=lambda: None, on_sound_ended=lambda: None):
        on_sound_started()
        self.spoken.append(text)
        self.moods.append(mood)
        self.speaking.set()
        if self._blocks:
            self._stopped.wait(WAIT_SECONDS)
        on_sound_ended()

    def prepare(self, text, mood):
        self.prepared.append((text, mood))

    def forget_prepared(self):
        self.forget_calls += 1

    def stop(self):
        self.stop_calls += 1
        self._stopped.set()


def wait_until(condition):
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, "the headset did not change in time"
        time.sleep(0.01)


def voice_parts(listener, mouth, listener_problem=None, mouth_problem=None):
    return SimpleNamespace(
        listener=listener,
        mouth=mouth,
        listener_problem=listener_problem,
        mouth_problem=mouth_problem,
    )


class FakeClock:
    """A clock that moves only when a test moves it."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeHeardLog:
    def __init__(self):
        self.lines = []

    def add(self, outcome, text):
        self.lines.append((outcome, text))


def started_headset(
    window, ears, mouth, clock=time.monotonic, config=DEFAULT_CONFIG, heard_log=None
):
    """A headset whose voice parts are ready, after one heard line that is taken away again."""

    def build_parts(
        config, announce, on_started, on_ended, on_heard_so_far, on_level, on_line, on_lasted
    ):
        ears.on_started = on_started
        ears.on_ended = on_ended
        ears.on_heard_so_far = on_heard_so_far
        ears.on_sound_level = on_level
        ears.on_microphone_line = on_line
        ears.on_speech_lasted = on_lasted
        return voice_parts(listener=ears, mouth=mouth)

    headset = Headset(config, window, build_parts, clock=clock, heard_log=heard_log)
    headset.start()
    ears.hear("Ready?")
    assert headset.next_utterance() == "Ready?"
    if heard_log is not None:
        heard_log.lines.clear()
    window.heard.clear()
    window.heard_so_far.clear()
    window.listening.clear()
    window.awaited.clear()
    return headset


@pytest.fixture
def window():
    return FakeHeadsetWindow()


@pytest.fixture
def ears():
    return FakeEars()


def test_a_passed_on_line_is_logged_as_passed_on(window, ears):
    heard_log = FakeHeardLog()
    headset = started_headset(window, ears, FakeMouth(), heard_log=heard_log)

    ears.hear("How is the build?")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert heard_log.lines == [("passed-on", "How is the build?")]


def test_a_line_while_listening_is_muted_is_logged_as_dropped_muted(window, ears):
    heard_log = FakeHeardLog()
    headset = started_headset(window, ears, FakeMouth(), heard_log=heard_log)

    headset.mute_listening()
    ears.hear("A talk with somebody else.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert heard_log.lines == [("dropped-muted", "A talk with somebody else.")]


def test_an_utterance_without_text_is_logged_as_dropped_empty_and_not_passed_on(window, ears):
    heard_log = FakeHeardLog()
    headset = started_headset(window, ears, FakeMouth(), heard_log=heard_log)

    ears.hear("")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert heard_log.lines == [("dropped-empty", "")]
    assert window.heard == []


def test_a_short_sound_while_jarvia_speaks_is_logged_as_dropped_jarvia_spoke(window, ears):
    heard_log = FakeHeardLog()
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, heard_log=heard_log)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("A long answer.")
    wait_until(lambda: window.heard_so_far == [""])
    mouth.stop()
    speaking.join(WAIT_SECONDS)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert heard_log.lines == [("dropped-jarvia-spoke", "A long answer.")]


def test_a_stop_word_while_jarvia_speaks_is_logged_as_stopped_jarvia(window, ears):
    heard_log = FakeHeardLog()
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG, heard_log=heard_log)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("Stop.")
    speaking.join(WAIT_SECONDS)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert heard_log.lines == [("stopped-jarvia", "Stop.")]


def test_a_heard_utterance_reaches_the_conversation_as_text(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)
    brain = FakeBrain([["It is done."]])
    ears.hear("How is the build?")
    ears.end()

    def end_after_the_answer():
        wait_until(lambda: "It is done." in window.spoken)
        window.end_conversation()

    threading.Thread(target=end_after_the_answer, daemon=True).start()
    run_conversation(headset, brain, headset)

    assert brain.questions == ["How is the build?"]
    assert window.heard == ["How is the build?"]
    assert window.spoken == ["It is done."]
    assert mouth.spoken == ["It is done."]


def test_a_marked_answer_shows_without_its_mark_and_the_mouth_gets_the_mood(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)
    brain = FakeBrain([["[grave] The build broke."]])
    ears.hear("How is the build?")
    ears.end()

    def end_after_the_answer():
        wait_until(lambda: "The build broke." in window.spoken)
        window.end_conversation()

    threading.Thread(target=end_after_the_answer, daemon=True).start()
    run_conversation(headset, brain, headset)

    assert window.spoken == ["The build broke."]
    assert mouth.spoken == ["The build broke."]
    assert mouth.moods == [Mood.GRAVE]


def test_the_window_shows_the_listening_while_an_utterance_is_recorded(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    ears.hear("How is the build?")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.listening == ["started", "ended", "ended"]


def test_the_window_shows_what_was_heard_so_far(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    ears.hear("How is the build?")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard_so_far == ["How is the build?"]


def test_a_sound_level_from_the_voice_parts_reaches_the_window(window, ears):
    started_headset(window, ears, FakeMouth())

    ears.on_sound_level(0.4)

    assert window.sound_levels == [0.4]


def test_a_line_about_the_microphone_is_shown_and_spoken(window, ears):
    mouth = FakeMouth()
    started_headset(window, ears, mouth)

    ears.on_microphone_line("Your microphone sends only silence.")

    assert window.spoken == ["Your microphone sends only silence."]
    assert mouth.spoken == ["Your microphone sends only silence."]


def test_a_line_about_the_microphone_waits_until_the_answer_is_spoken(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    answer = threading.Thread(target=headset.say, args=("It is done.",), daemon=True)
    answer.start()
    mouth.speaking.wait(WAIT_SECONDS)

    line = "Your microphone sends only silence."
    microphone_line = threading.Thread(target=ears.on_microphone_line, args=(line,), daemon=True)
    microphone_line.start()
    microphone_line.join(0.2)

    assert mouth.spoken == ["It is done."]
    mouth.stop()
    answer.join(WAIT_SECONDS)
    microphone_line.join(WAIT_SECONDS)
    assert mouth.spoken == ["It is done.", line]


@pytest.mark.parametrize("config", [DEFAULT_CONFIG, STOP_WORD_CONFIG], ids=["speech", "stop word"])
def test_a_short_sound_while_jarvia_speaks_is_dropped(window, ears, config):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=config)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("A long answer.")
    wait_until(lambda: window.heard_so_far == [""])
    assert mouth.stop_calls == 0
    mouth.stop()
    speaking.join(WAIT_SECONDS)
    ears.hear("Thanks.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard == ["Thanks."]
    assert window.heard_so_far == ["", "Thanks."]


@pytest.mark.parametrize("words", ["How is the build going on the", "Stop."])
def test_a_dropped_utterance_clears_the_words_already_shown(window, ears, words):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))

    def jarvia_starts_to_speak():
        speaking.start()
        mouth.speaking.wait(WAIT_SECONDS)

    ears.hear_in_parts("How is the build", words, between=jarvia_starts_to_speak)
    wait_until(lambda: window.heard_so_far[-1:] == [""])
    mouth.stop()
    speaking.join(WAIT_SECONDS)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard_so_far == ["How is the build", ""]
    assert window.heard == []


def test_prepare_reaches_the_mouth_and_shows_nothing(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)

    headset.prepare("The next sentence.", Mood.GRAVE)

    assert mouth.prepared == [("The next sentence.", Mood.GRAVE)]
    assert window.spoken == []
    end_listening(headset, ears)


def test_a_muted_voice_prepares_nothing_and_forgets_what_was_prepared(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)

    headset.mute_voice()
    headset.prepare("Nobody hears this.", Mood.PLAIN)

    assert mouth.prepared == []
    assert mouth.forget_calls == 1
    end_listening(headset, ears)


def test_without_a_mouth_prepare_does_nothing(window, ears):
    headset = started_headset(window, ears, None)

    headset.prepare("Nobody hears this.", Mood.PLAIN)

    end_listening(headset, ears)


def test_after_a_cut_the_rest_of_the_answer_is_not_prepared(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("Stop.")
    speaking.join(WAIT_SECONDS)
    headset.prepare("The rest of the answer.", Mood.PLAIN)

    assert mouth.prepared == []
    wait_until(lambda: mouth.forget_calls >= 1)
    end_listening(headset, ears)


def test_stop_alone_cuts_the_answer_off_and_silences_its_rest(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("Stop.")
    speaking.join(WAIT_SECONDS)
    headset.say("The rest of the answer.")

    assert mouth.stop_calls == 1
    assert mouth.spoken == ["A long answer."]
    assert window.spoken == ["A long answer.", "The rest of the answer."]
    # The conversation was answering, so the word does not reach it.
    ears.end()
    headset.join(WAIT_SECONDS)
    assert window.heard == []


def test_quiet_while_the_conversation_waits_cuts_the_speech_and_reaches_the_conversation(
    window, ears
):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG)
    taken = []
    waiting = threading.Thread(target=lambda: taken.append(headset.next_utterance()))
    waiting.start()
    window.awaited.wait(WAIT_SECONDS)
    reading = threading.Thread(target=headset.say, args=("A sentence of the book.",))
    reading.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("Quiet!")
    reading.join(WAIT_SECONDS)
    waiting.join(WAIT_SECONDS)

    assert mouth.stop_calls == 1
    assert taken == ["Quiet!"]
    headset.say("The next notice.")
    assert mouth.spoken == ["A sentence of the book.", "The next notice."]


def test_lasting_speech_stops_jarvia_and_the_line_reaches_the_conversation(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear_lasting_speech("Wait, what about the tests?")
    speaking.join(WAIT_SECONDS)
    headset.say("The rest of the answer.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert mouth.stop_calls == 1
    assert mouth.spoken == ["A long answer."]
    assert window.spoken == ["A long answer.", "The rest of the answer."]
    assert window.heard == ["Wait, what about the tests?"]
    assert window.heard_so_far[-1] == "Wait, what about the tests?"


@pytest.mark.parametrize("words", ["Stop.", "Quiet!"])
def test_a_stop_word_is_an_ordinary_line_when_speech_stops_jarvia(window, ears, words):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear_lasting_speech(words)
    speaking.join(WAIT_SECONDS)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert mouth.stop_calls == 1
    assert window.heard == [words]


def test_jarvia_waits_with_an_answer_until_the_owner_has_finished(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)
    answer = threading.Thread(target=headset.say, args=("It is done.",))
    spoken_while_the_owner_spoke = []

    def an_answer_arrives():
        answer.start()
        wait_until(lambda: "It is done." in window.spoken)
        answer.join(0.2)
        spoken_while_the_owner_spoke.extend(mouth.spoken)

    ears.hear_in_parts("Could you", "Could you check the build?", between=an_answer_arrives)
    ears.end()
    headset.join(WAIT_SECONDS)
    answer.join(WAIT_SECONDS)

    assert spoken_while_the_owner_spoke == []
    assert mouth.spoken == ["It is done."]
    assert window.heard == ["Could you check the build?"]


def test_lasting_speech_while_a_sentence_waits_speaks_it_after_the_owner(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)
    answer = threading.Thread(target=headset.say, args=("The second sentence.",))
    spoken_while_the_owner_spoke = []

    def the_owner_keeps_speaking():
        answer.start()
        wait_until(lambda: "The second sentence." in window.spoken)
        ears.on_speech_lasted()
        answer.join(0.2)
        spoken_while_the_owner_spoke.extend(mouth.spoken)

    ears.hear_in_parts("Wait", "Wait, one more thing.", between=the_owner_keeps_speaking)
    ears.end()
    headset.join(WAIT_SECONDS)
    answer.join(WAIT_SECONDS)
    headset.say("The third sentence.")

    assert spoken_while_the_owner_spoke == []
    assert mouth.stop_calls == 0
    assert mouth.spoken == ["The second sentence.", "The third sentence."]
    assert window.heard == ["Wait, one more thing."]


def test_muting_the_voice_while_a_sentence_waits_for_the_owner_silences_it(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)
    answer = threading.Thread(target=headset.say, args=("It is done.",))

    def the_owner_mutes_the_voice_while_speaking():
        answer.start()
        wait_until(lambda: "It is done." in window.spoken)
        headset.mute_voice()

    ears.hear_in_parts("Could", "Could you", between=the_owner_mutes_the_voice_while_speaking)
    ears.end()
    headset.join(WAIT_SECONDS)
    answer.join(WAIT_SECONDS)

    assert mouth.spoken == []


def test_with_a_stop_word_jarvia_does_not_wait_for_the_owner(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG)
    spoken_while_the_owner_spoke = []

    def an_answer_arrives():
        headset.say("It is done.")
        spoken_while_the_owner_spoke.extend(mouth.spoken)

    ears.hear_in_parts("Could you", "Could you check the build?", between=an_answer_arrives)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert spoken_while_the_owner_spoke == ["It is done."]


def test_muted_listening_lets_lasting_speech_not_stop_jarvia(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    headset.mute_listening()
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear_lasting_speech("This is a talk with somebody else.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert mouth.stop_calls == 0
    assert window.heard == []
    mouth.stop()
    speaking.join(WAIT_SECONDS)


def test_a_part_that_fails_at_the_start_leaves_jarvia_with_text_and_one_sentence(window):
    def build_parts(config, announce, on_started, on_ended, on_heard_so_far, on_level, *_):
        raise RuntimeError("There is no microphone.")

    headset = Headset(DEFAULT_CONFIG, window, build_parts)
    headset.start()
    headset.join(WAIT_SECONDS)
    headset.say("It is done.")

    assert window.notes == [
        "The voice does not work, so I go on with text only: There is no microphone."
    ]
    assert window.spoken == ["It is done."]


def test_a_microphone_that_stops_leaves_the_mouth_speaking(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)

    ears.fail(AudioSourceError("The microphone Headset gives no sound any more."))
    headset.join(WAIT_SECONDS)
    headset.say("It is done.")

    assert window.notes == [
        "I cannot hear you, so type to me. I still speak: "
        "The microphone Headset gives no sound any more."
    ]
    assert mouth.spoken == ["It is done."]
    assert window.spoken == ["It is done."]


def test_a_transcriber_that_stops_leaves_the_mouth_speaking(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)

    ears.fail(TranscriberError("The speech model stopped."))
    headset.join(WAIT_SECONDS)
    headset.say("It is done.")

    assert window.notes == [
        "I cannot hear you, so type to me. I still speak: The speech model stopped."
    ]
    assert mouth.spoken == ["It is done."]


def test_a_mouth_that_fails_leaves_the_text_in_the_window_and_the_listener_going(window, ears):
    class FailingMouth(FakeMouth):
        def say(self, text, mood=None, **sound_reports):
            raise OSError("the output is gone")

    headset = started_headset(window, ears, FailingMouth())

    headset.say("It is done.")
    headset.say("Tests pass.")
    ears.hear("Thanks.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.spoken == ["It is done.", "Tests pass."]
    assert window.notes == [
        "I cannot speak, so read my answers. I still hear you: the output is gone"
    ]
    assert window.heard == ["Thanks."]


def test_a_mouth_that_failed_speaks_again_once_its_output_is_back(window, ears):
    class MouthWithoutOutputAtFirst(FakeMouth):
        output_is_there = False

        def say(self, text, mood=None, **sound_reports):
            if not self.output_is_there:
                raise ValueError("no sound output has a name like 'Example Buds'")
            super().say(text, mood, **sound_reports)

    mouth = MouthWithoutOutputAtFirst()
    headset = started_headset(window, ears, mouth)

    headset.say("It is done.")
    mouth.output_is_there = True
    headset.say("Tests pass.")
    mouth.output_is_there = False
    headset.say("One more thing.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert mouth.spoken == ["Tests pass."]
    assert window.spoken == ["It is done.", "Tests pass.", "One more thing."]
    problem = "no sound output has a name like 'Example Buds'"
    assert window.notes[0] == f"I cannot speak, so read my answers. I still hear you: {problem}"
    assert window.notes[1] in SPEAKING_BACK_NOTES
    assert window.notes[2] == f"I cannot speak, so read my answers. I still hear you: {problem}"
    assert len(window.notes) == 3


class SwitchableMouth(FakeMouth):
    """Speaks while its output is there, and fails while it is gone."""

    output_is_there = True

    def say(self, text, mood=None, **sound_reports):
        if not self.output_is_there:
            raise OSError("the output is gone")
        super().say(text, mood, **sound_reports)


SPEAKING_FAILED = "I cannot speak, so read my answers. I still hear you: the output is gone"


def test_the_note_comes_again_after_a_minute_of_failed_sentences(window, ears):
    mouth = SwitchableMouth()
    mouth.output_is_there = False
    clock = FakeClock()
    headset = started_headset(window, ears, mouth, clock)

    headset.say("It is done.")
    clock.now += SPEAKING_NOTE_AGAIN_SECONDS
    headset.say("Tests pass.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes == [SPEAKING_FAILED, SPEAKING_FAILED]


def test_the_note_does_not_come_again_within_a_minute(window, ears):
    mouth = SwitchableMouth()
    mouth.output_is_there = False
    clock = FakeClock()
    headset = started_headset(window, ears, mouth, clock)

    headset.say("It is done.")
    clock.now += SPEAKING_NOTE_AGAIN_SECONDS - 1
    headset.say("Tests pass.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes == [SPEAKING_FAILED]


def test_a_spoken_sentence_after_failures_shows_that_speech_is_back(window, ears):
    mouth = SwitchableMouth()
    mouth.output_is_there = False
    headset = started_headset(window, ears, mouth, FakeClock())

    headset.say("It is done.")
    mouth.output_is_there = True
    headset.say("Tests pass.")
    headset.say("One more thing.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes[0] == SPEAKING_FAILED
    assert window.notes[1] in SPEAKING_BACK_NOTES
    assert len(window.notes) == 2


def test_a_spoken_sentence_without_a_failure_before_shows_no_note(window, ears):
    headset = started_headset(window, ears, SwitchableMouth(), FakeClock())

    headset.say("It is done.")
    headset.say("Tests pass.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes == []


def test_a_later_failure_is_logged_without_a_traceback_and_without_the_text(window, ears, caplog):
    mouth = SwitchableMouth()
    mouth.output_is_there = False
    headset = started_headset(window, ears, mouth, FakeClock())

    with caplog.at_level(logging.WARNING, logger="jarvia.desk.headset"):
        headset.say("The secret plan is ready.")
        headset.say("The second secret is here.")
        mouth.output_is_there = True
        headset.say("The third secret.")
    ears.end()
    headset.join(WAIT_SECONDS)

    records = [r for r in caplog.records if r.name == "jarvia.desk.headset"]
    assert [r.getMessage() for r in records] == [
        "mouth_failed",
        "mouth_failed_again: the output is gone",
        "mouth_back",
    ]
    assert records[0].exc_info is not None
    assert records[1].exc_info is None
    assert "secret" not in caplog.text


def test_without_a_listener_the_mouth_speaks_and_the_window_says_why(window):
    mouth = FakeMouth()

    def build_parts(config, announce, on_started, on_ended, on_heard_so_far, on_level, *_):
        return voice_parts(None, mouth, listener_problem="The speech model is broken.")

    headset = Headset(DEFAULT_CONFIG, window, build_parts)
    headset.start()
    headset.join(WAIT_SECONDS)
    headset.say("It is done.")

    assert window.notes == [
        "I cannot hear you, so type to me. I still speak: The speech model is broken."
    ]
    assert mouth.spoken == ["It is done."]
    assert window.spoken == ["It is done."]


def test_without_a_mouth_heard_lines_reach_the_window_and_the_window_says_why(window, ears):
    def build_parts(config, announce, on_started, on_ended, on_heard_so_far, on_level, *_):
        ears.on_started = on_started
        ears.on_ended = on_ended
        return voice_parts(ears, None, mouth_problem="The voice is missing.")

    headset = Headset(DEFAULT_CONFIG, window, build_parts)
    headset.start()
    headset.say("It is done.")
    ears.hear("Thanks.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes == [
        "I cannot speak, so read my answers. I still hear you: The voice is missing."
    ]
    assert window.spoken == ["It is done."]
    assert window.heard == ["Thanks."]


def test_the_lines_about_a_fetched_model_go_away_when_the_voice_is_ready(window, ears):
    def build_parts(config, announce, on_started, on_ended, on_heard_so_far, on_level, *_):
        announce("Fetching the speech model small, 488 MB.")
        ears.on_started = on_started
        ears.on_ended = on_ended
        return voice_parts(listener=ears, mouth=FakeMouth())

    headset = Headset(DEFAULT_CONFIG, window, build_parts)
    headset.start()
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes == ["Fetching the speech model small, 488 MB.", ""]


class PartsInTurn:
    """Builds the parts of the headset: the next ears and mouth each time, or a failure."""

    def __init__(self, *parts):
        self.configs = []
        self._parts = list(parts)

    def __call__(
        self,
        config,
        announce,
        on_utterance_started,
        on_utterance_ended,
        on_heard,
        on_level,
        on_line,
        on_lasted,
    ):
        self.configs.append(config)
        ears, mouth = self._parts.pop(0)
        if isinstance(ears, Exception):
            raise ears
        ears.on_started = on_utterance_started
        ears.on_ended = on_utterance_ended
        ears.on_heard_so_far = on_heard
        ears.on_speech_lasted = on_lasted
        return voice_parts(listener=ears, mouth=mouth)


def ready_headset(window, build_parts, first_ears):
    """A headset whose first parts are in use, after one heard line that is taken away again."""
    headset = Headset(DEFAULT_CONFIG, window, build_parts)
    headset.start()
    first_ears.hear("Ready?")
    assert headset.next_utterance() == "Ready?"
    return headset


def test_changed_ears_stop_the_old_listener_and_the_new_one_hears(window):
    old_ears, new_ears = FakeEars(), FakeEars()
    build_parts = PartsInTurn((old_ears, FakeMouth()), (new_ears, FakeMouth()))
    headset = ready_headset(window, build_parts, old_ears)
    new_config = changed_config(DEFAULT_CONFIG, EarsConfig, pause_seconds=2.5)

    headset.use_config(new_config)
    new_ears.hear("Are you there?")

    assert headset.next_utterance() == "Are you there?"
    assert old_ears.stop_calls == 1
    assert build_parts.configs == [DEFAULT_CONFIG, new_config]
    [note] = window.notes
    assert note in NEW_SOUND_SETTINGS_NOTES
    end_listening(headset, new_ears)


def has_new_sound_settings_note(window):
    return any(note in NEW_SOUND_SETTINGS_NOTES for note in window.notes)


def end_listening(headset, ears):
    """End the thread of the headset, so that it does not outlive the test."""
    ears.end()
    headset.join(WAIT_SECONDS)


def test_new_sound_settings_forget_what_the_old_mouth_prepared(window):
    old_ears, new_ears = FakeEars(), FakeEars()
    old_mouth, new_mouth = FakeMouth(), FakeMouth()
    build_parts = PartsInTurn((old_ears, old_mouth), (new_ears, new_mouth))
    headset = ready_headset(window, build_parts, old_ears)
    headset.prepare("Made with the old voice.", Mood.PLAIN)

    headset.use_config(changed_config(DEFAULT_CONFIG, MouthConfig, speed=1.5))
    wait_until(lambda: has_new_sound_settings_note(window))

    assert old_mouth.forget_calls == 1
    assert new_mouth.forget_calls == 0
    end_listening(headset, new_ears)


def test_a_changed_mouth_speaks_the_next_sentence(window):
    old_ears, new_ears = FakeEars(), FakeEars()
    old_mouth, new_mouth = FakeMouth(), FakeMouth()
    build_parts = PartsInTurn((old_ears, old_mouth), (new_ears, new_mouth))
    headset = ready_headset(window, build_parts, old_ears)

    headset.say("Before.")
    headset.use_config(changed_config(DEFAULT_CONFIG, MouthConfig, speed=1.5))
    wait_until(lambda: has_new_sound_settings_note(window))
    headset.say("After.")

    assert old_mouth.spoken == ["Before."]
    assert new_mouth.spoken == ["After."]
    end_listening(headset, new_ears)


def test_speech_cuts_off_the_old_mouth_that_still_speaks_after_a_change(window):
    old_ears, new_ears = FakeEars(), FakeEars()
    old_mouth, new_mouth = FakeMouth(blocks=True), FakeMouth()
    build_parts = PartsInTurn((old_ears, old_mouth), (new_ears, new_mouth))
    headset = ready_headset(window, build_parts, old_ears)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    old_mouth.speaking.wait(WAIT_SECONDS)

    headset.use_config(changed_config(DEFAULT_CONFIG, MouthConfig, speed=1.5))
    wait_until(lambda: has_new_sound_settings_note(window))
    new_ears.hear_lasting_speech("Wait a moment.")
    speaking.join(WAIT_SECONDS)

    assert not speaking.is_alive()
    assert old_mouth.stop_calls == 1
    end_listening(headset, new_ears)


@pytest.mark.parametrize(
    "new_config",
    [
        replace(DEFAULT_CONFIG),
        changed_config(DEFAULT_CONFIG, BrainConfig, command="another-claude"),
    ],
    ids=["equal sections", "another section"],
)
def test_settings_without_a_sound_change_build_nothing_and_stop_nothing(window, new_config):
    ears = FakeEars()
    build_parts = PartsInTurn((ears, FakeMouth()))
    headset = ready_headset(window, build_parts, ears)

    headset.use_config(new_config)
    ears.hear("Still here?")

    assert headset.next_utterance() == "Still here?"
    assert ears.stop_calls == 0
    assert build_parts.configs == [DEFAULT_CONFIG]
    end_listening(headset, ears)


def test_parts_that_do_not_build_give_the_note_and_a_later_change_builds_again(window):
    first_ears, last_ears = FakeEars(), FakeEars()
    build_parts = PartsInTurn(
        (first_ears, FakeMouth()),
        (RuntimeError("There is no microphone."), None),
        (last_ears, FakeMouth()),
    )
    headset = ready_headset(window, build_parts, first_ears)
    broken_config = changed_config(DEFAULT_CONFIG, EarsConfig, device="Gone headset")
    last_config = changed_config(DEFAULT_CONFIG, EarsConfig, device="Desk headset")

    headset.use_config(broken_config)
    wait_until(lambda: len(window.notes) == 1)
    headset.join(WAIT_SECONDS)
    headset.use_config(last_config)
    last_ears.hear("Better now?")

    assert headset.next_utterance() == "Better now?"
    assert build_parts.configs == [DEFAULT_CONFIG, broken_config, last_config]
    failure_note, new_settings_note = window.notes
    assert failure_note == (
        "The voice does not work, so I go on with text only: There is no microphone."
    )
    assert new_settings_note in NEW_SOUND_SETTINGS_NOTES
    end_listening(headset, last_ears)


def test_the_start_line_is_spoken_once_before_the_first_heard_line(window):
    ears, mouth = FakeEars(), FakeMouth()
    headset = Headset(DEFAULT_CONFIG, window, PartsInTurn((ears, mouth)), start_line="I am back.")
    headset.start()
    ears.hear("Ready?")

    assert headset.next_utterance() == "Ready?"
    # The line was said before the headset began to hear, so it is there by now.
    assert window.spoken == ["I am back."]
    assert mouth.spoken == ["I am back."]
    end_listening(headset, ears)


def test_new_sound_settings_do_not_say_the_start_line_again(window):
    old_ears, new_ears = FakeEars(), FakeEars()
    new_mouth = FakeMouth()
    build_parts = PartsInTurn((old_ears, FakeMouth()), (new_ears, new_mouth))
    headset = Headset(DEFAULT_CONFIG, window, build_parts, start_line="I am back.")
    headset.start()
    old_ears.hear("Ready?")
    assert headset.next_utterance() == "Ready?"

    headset.use_config(changed_config(DEFAULT_CONFIG, MouthConfig, speed=1.5))
    new_ears.hear("Still here?")

    assert headset.next_utterance() == "Still here?"
    assert window.spoken == ["I am back."]
    assert new_mouth.spoken == []
    end_listening(headset, new_ears)


def test_without_a_mouth_the_start_line_is_only_shown(window):
    ears = FakeEars()
    headset = Headset(DEFAULT_CONFIG, window, PartsInTurn((ears, None)), start_line="I am back.")
    headset.start()
    ears.hear("Ready?")

    assert headset.next_utterance() == "Ready?"
    assert window.spoken == ["I am back."]
    end_listening(headset, ears)


def test_when_the_voice_fails_the_start_line_is_still_shown(window):
    headset = Headset(
        DEFAULT_CONFIG,
        window,
        PartsInTurn((RuntimeError("no sound card"), None)),
        start_line="I am back.",
    )
    headset.start()
    headset.join(WAIT_SECONDS)

    assert window.spoken == ["I am back."]


def test_without_a_start_line_nothing_is_said(window):
    ears, mouth = FakeEars(), FakeMouth()
    headset = Headset(DEFAULT_CONFIG, window, PartsInTurn((ears, mouth)))
    headset.start()
    ears.hear("Ready?")

    assert headset.next_utterance() == "Ready?"
    assert window.spoken == []
    assert mouth.spoken == []
    end_listening(headset, ears)


def test_a_muted_voice_shows_the_text_and_speaks_nothing(window, ears):
    mouth = FakeMouth()
    headset = started_headset(window, ears, mouth)

    headset.mute_voice()
    headset.say("It is done.")

    assert window.spoken == ["It is done."]
    assert mouth.spoken == []


def test_muting_the_voice_stops_the_sentence_that_is_spoken(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    headset.mute_voice()
    speaking.join(WAIT_SECONDS)

    assert not speaking.is_alive()
    assert mouth.stop_calls == 1


def test_an_unmuted_voice_speaks_the_next_sentence_of_the_same_answer(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)
    headset.mute_voice()
    speaking.join(WAIT_SECONDS)
    headset.say("Said while muted.")

    headset.unmute_voice()
    headset.say("The rest of the answer.")

    assert mouth.spoken == ["A long answer.", "The rest of the answer."]


def test_a_muted_voice_shows_no_note_about_speaking(window, ears):
    class FailingMouth(FakeMouth):
        def say(self, text, mood=None, **sound_reports):
            raise OSError("the output is gone")

    headset = started_headset(window, ears, FailingMouth())

    headset.mute_voice()
    headset.say("It is done.")

    assert window.spoken == ["It is done."]
    assert window.notes == []


def test_a_spoken_sentence_reports_its_sound_to_the_window(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    headset.say("It is done.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.speaking == ["started", "ended"]


def test_a_muted_voice_reports_no_sound(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    headset.mute_voice()
    headset.say("It is done.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.speaking == []


def test_a_missing_mouth_reports_no_sound(window, ears):
    headset = started_headset(window, ears, mouth=None)

    headset.say("It is done.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.spoken == ["It is done."]
    assert window.speaking == []


def test_a_mouth_that_fails_reports_no_sound(window, ears):
    class FailingMouth(FakeMouth):
        def say(self, text, mood=None, **sound_reports):
            raise OSError("the output is gone")

    headset = started_headset(window, ears, FailingMouth())

    headset.say("It is done.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.speaking == []


def test_a_cut_off_sentence_reports_the_end_of_its_sound(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    assert window.speaking == ["started"]

    headset.mute_voice()
    speaking.join(WAIT_SECONDS)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.speaking == ["started", "ended"]


def test_muted_listening_passes_on_no_heard_line(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    headset.mute_listening()
    ears.hear("This is a talk with somebody else.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard == []


def test_muted_listening_reports_no_partial_text_no_listening_state_and_no_sound_level(
    window, ears
):
    headset = started_headset(window, ears, FakeMouth())
    headset.mute_listening()
    window.heard_so_far.clear()
    window.listening.clear()

    ears.on_sound_level(0.4)
    ears.hear_in_parts("This is", "This is a talk.", between=lambda: None)
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard_so_far == []
    assert "started" not in window.listening
    assert window.sound_levels == []


def test_muting_listening_clears_the_partial_text_and_ends_the_listening_state(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    headset.mute_listening()

    assert window.heard_so_far == [""]
    assert window.listening == ["ended"]


def test_muted_listening_drops_a_stop_word_while_jarvia_speaks(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth, config=STOP_WORD_CONFIG)
    headset.mute_listening()
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("Stop.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert mouth.stop_calls == 0
    assert window.heard == []
    mouth.stop()
    speaking.join(WAIT_SECONDS)


def test_unmuted_listening_passes_on_the_next_heard_line(window, ears):
    headset = started_headset(window, ears, FakeMouth())
    headset.mute_listening()

    ears.hear("Dropped.")
    ears.run_between_utterances(headset.unmute_listening)
    ears.hear("Heard.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard == ["Heard."]


def test_a_line_begun_while_listening_was_muted_is_dropped_after_the_unmute(window, ears):
    headset = started_headset(window, ears, FakeMouth())
    headset.mute_listening()

    ears.hear_in_parts("A talk", "A talk with somebody else.", between=headset.unmute_listening)
    ears.hear("Heard.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard == ["Heard."]


def test_a_line_muted_while_it_is_spoken_is_dropped(window, ears):
    headset = started_headset(window, ears, FakeMouth())

    ears.hear_in_parts("A talk", "A talk with somebody else.", between=headset.mute_listening)
    ears.run_between_utterances(headset.unmute_listening)
    ears.hear("Heard.")
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.heard == ["Heard."]

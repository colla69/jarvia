import queue
import threading
import time
from types import SimpleNamespace

import pytest

from fakes import FakeBrain
from jarvia.conversation import run_conversation
from jarvia.desk.headset import Headset
from jarvia.voice.audio_source import AudioSourceError
from jarvia.voice.transcriber import TranscriberError

WAIT_SECONDS = 5


class FakeHeadsetWindow:
    """The window as the headset sees it. A heard line waits for the conversation."""

    def __init__(self):
        self.spoken = []
        self.heard = []
        self.notes = []
        self.listening = []
        self.heard_so_far = []
        self.awaited = threading.Event()
        self._lines = queue.Queue()

    def next_utterance(self):
        self.awaited.set()
        return self._lines.get(timeout=WAIT_SECONDS)

    def say(self, text):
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

    def report_heard_so_far(self, text):
        self.heard_so_far.append(text)

    def report_brain_failure(self):
        pass


class FakeEars:
    """Hears what a test hands it. Each utterance starts and ends when it is taken."""

    def __init__(self):
        self.on_started = None
        self.on_ended = None
        self.on_heard_so_far = lambda text: None
        self._items = queue.Queue()

    def hear(self, text):
        self._items.put(text)

    def hear_in_parts(self, partial, whole, between):
        """Shows `partial` first, runs `between`, then hears `whole` as the utterance."""
        self._items.put(SimpleNamespace(partial=partial, whole=whole, between=between))

    def fail(self, error):
        self._items.put(error)

    def end(self):
        self._items.put(None)

    def next_utterance(self):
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
    """Notes what it says. With `blocks`, each text lasts until `stop` is called."""

    def __init__(self, blocks=False):
        self.spoken = []
        self.stop_calls = 0
        self.speaking = threading.Event()
        self._blocks = blocks
        self._stopped = threading.Event()

    def say(self, text):
        self.spoken.append(text)
        self.speaking.set()
        if self._blocks:
            self._stopped.wait(WAIT_SECONDS)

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


def started_headset(window, ears, mouth):
    """A headset whose voice parts are ready, after one heard line that is taken away again."""

    def build_parts(announce, on_utterance_started, on_utterance_ended, on_heard_so_far):
        ears.on_started = on_utterance_started
        ears.on_ended = on_utterance_ended
        ears.on_heard_so_far = on_heard_so_far
        return voice_parts(listener=ears, mouth=mouth)

    headset = Headset(window, build_parts)
    headset.start()
    ears.hear("Ready?")
    assert headset.next_utterance() == "Ready?"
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


def test_what_is_heard_while_jarvia_speaks_is_dropped(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
    speaking = threading.Thread(target=headset.say, args=("A long answer.",))
    speaking.start()
    mouth.speaking.wait(WAIT_SECONDS)

    ears.hear("A long answer.")
    wait_until(lambda: "started" in window.listening)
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
    headset = started_headset(window, ears, mouth)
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


def test_stop_alone_cuts_the_answer_off_and_silences_its_rest(window, ears):
    mouth = FakeMouth(blocks=True)
    headset = started_headset(window, ears, mouth)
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
    headset = started_headset(window, ears, mouth)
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


def test_a_part_that_fails_at_the_start_leaves_jarvia_with_text_and_one_sentence(window):
    def build_parts(announce, on_utterance_started, on_utterance_ended, on_heard_so_far):
        raise RuntimeError("There is no microphone.")

    headset = Headset(window, build_parts)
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
        def say(self, text):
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


def test_without_a_listener_the_mouth_speaks_and_the_window_says_why(window):
    mouth = FakeMouth()

    def build_parts(announce, on_utterance_started, on_utterance_ended, on_heard_so_far):
        return voice_parts(None, mouth, listener_problem="The speech model is broken.")

    headset = Headset(window, build_parts)
    headset.start()
    headset.join(WAIT_SECONDS)
    headset.say("It is done.")

    assert window.notes == [
        "I cannot hear you, so type to me. I still speak: The speech model is broken."
    ]
    assert mouth.spoken == ["It is done."]
    assert window.spoken == ["It is done."]


def test_without_a_mouth_heard_lines_reach_the_window_and_the_window_says_why(window, ears):
    def build_parts(announce, on_utterance_started, on_utterance_ended, on_heard_so_far):
        ears.on_started = on_utterance_started
        ears.on_ended = on_utterance_ended
        return voice_parts(ears, None, mouth_problem="The voice is missing.")

    headset = Headset(window, build_parts)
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
    def build_parts(announce, on_utterance_started, on_utterance_ended, on_heard_so_far):
        announce("Fetching the speech model small, 488 MB.")
        ears.on_started = on_utterance_started
        ears.on_ended = on_utterance_ended
        return voice_parts(listener=ears, mouth=FakeMouth())

    headset = Headset(window, build_parts)
    headset.start()
    ears.end()
    headset.join(WAIT_SECONDS)

    assert window.notes == ["Fetching the speech model small, 488 MB.", ""]

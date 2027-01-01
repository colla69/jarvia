import numpy as np

from jarvia.voice.live_hearing import LiveHearing


def sound_of_length(length):
    return np.zeros(length, dtype=np.int16)


class FakeTranscriber:
    """Says how many samples it heard, and keeps count of its work."""

    def __init__(self, texts_by_length):
        self._texts_by_length = texts_by_length
        self.calls = 0

    def transcribe(self, sound):
        self.calls += 1
        return self._texts_by_length[len(sound)]


def test_shows_the_text_each_time_the_utterance_grew():
    shown = []
    live_hearing = LiveHearing(FakeTranscriber({1: " How ", 2: "How is the build?"}), shown.append)

    live_hearing.utterance_grew(sound_of_length(1))
    live_hearing.utterance_grew(sound_of_length(2))

    assert shown == ["How", "How is the build?"]


def test_the_finished_utterance_gets_the_last_text_without_hearing_it_again():
    transcriber = FakeTranscriber({1: "How", 2: "How is the build?"})
    live_hearing = LiveHearing(transcriber, lambda text: None)
    live_hearing.utterance_grew(sound_of_length(1))
    live_hearing.utterance_grew(sound_of_length(2))

    assert live_hearing.transcribe(sound_of_length(3)) == "How is the build?"
    assert transcriber.calls == 2


def test_the_text_of_one_utterance_does_not_stay_for_the_next():
    live_hearing = LiveHearing(FakeTranscriber({1: "Stop."}), lambda text: None)
    live_hearing.utterance_grew(sound_of_length(1))
    live_hearing.transcribe(sound_of_length(1))

    assert live_hearing.transcribe(sound_of_length(1)) == ""


def test_an_empty_text_is_not_shown():
    shown = []
    live_hearing = LiveHearing(FakeTranscriber({1: " "}), shown.append)

    live_hearing.utterance_grew(sound_of_length(1))

    assert shown == []

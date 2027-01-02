import numpy as np

from jarvia.voice.microphone_listener import MicrophoneListener


def sound_number(number):
    """A made-up utterance that a fake transcriber can tell apart from the others."""
    return np.full(4, number, dtype=np.int16)


class FakeTranscriber:
    def __init__(self, texts_by_number):
        self._texts_by_number = texts_by_number

    def transcribe(self, sound):
        return self._texts_by_number[int(sound[0])]


def test_an_utterance_becomes_its_text():
    listener = MicrophoneListener([sound_number(1)], FakeTranscriber({1: " How is the build? "}))

    assert listener.next_utterance() == "How is the build?"


def test_an_utterance_without_text_gives_an_empty_text():
    transcriber = FakeTranscriber({1: "", 2: "  ", 3: "Stop."})
    listener = MicrophoneListener([sound_number(1), sound_number(2), sound_number(3)], transcriber)

    assert listener.next_utterance() == ""
    assert listener.next_utterance() == ""
    assert listener.next_utterance() == "Stop."


def test_stop_closes_the_source_and_ends_the_input():
    closed = []
    listener = MicrophoneListener(
        [sound_number(1), sound_number(2)],
        FakeTranscriber({1: "One.", 2: "Two."}),
        close_source=lambda: closed.append(True),
    )

    listener.stop()

    assert closed == [True]
    assert listener.next_utterance() is None


def test_no_more_utterances_ends_the_input():
    listener = MicrophoneListener([sound_number(1)], FakeTranscriber({1: "One."}))

    assert listener.next_utterance() == "One."
    assert listener.next_utterance() is None

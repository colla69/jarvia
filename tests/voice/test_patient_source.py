import logging
import threading

from jarvia.voice.audio_source import AudioSourceError
from jarvia.voice.patient_source import HEARING_BACK_NOTES, PatientSource

NO_WAIT = 0.0


class FakeSource:
    """Each call of `frames` plays the next script: frames, and then perhaps an error."""

    def __init__(self, *scripts):
        self._scripts = list(scripts)
        self.opened = 0
        self.is_closed = False

    def frames(self):
        self.opened += 1
        for item in self._scripts.pop(0):
            if isinstance(item, Exception):
                raise item
            yield item

    def close(self):
        self.is_closed = True


def away():
    return AudioSourceError("The microphone Example Buds cannot be opened.")


def test_gives_the_frames_of_a_source_that_works_and_reports_nothing():
    notes = []
    source = FakeSource(["one", "two"])

    assert list(PatientSource(source, notes.append, NO_WAIT).frames()) == ["one", "two"]
    assert notes == []
    assert source.opened == 1


def test_a_source_that_is_away_is_tried_again_and_reported_once():
    notes = []
    source = FakeSource([away()], [away()], ["one"])

    assert list(PatientSource(source, notes.append, NO_WAIT).frames()) == ["one"]
    assert source.opened == 3
    lost_note, back_note = notes
    assert lost_note == (
        "I cannot hear you, so type to me. I keep trying, and I hear you again when the "
        "microphone is there: The microphone Example Buds cannot be opened."
    )
    assert back_note in HEARING_BACK_NOTES


def test_a_source_that_is_lost_in_the_middle_goes_on_when_it_is_back():
    notes = []
    source = FakeSource(["one", away()], ["two"])

    assert list(PatientSource(source, notes.append, NO_WAIT).frames()) == ["one", "two"]
    assert len(notes) == 2


def test_a_source_that_is_lost_twice_is_reported_twice():
    notes = []
    source = FakeSource([away()], ["one", away()], ["two"])

    list(PatientSource(source, notes.append, NO_WAIT).frames())

    assert [note.startswith("I cannot hear you") for note in notes] == [True, False, True, False]


def test_close_ends_the_wait_for_a_source_that_is_away():
    source = FakeSource([away()])
    patient = PatientSource(source, lambda note: None, retry_seconds=60)
    heard = []
    thread = threading.Thread(target=lambda: heard.extend(patient.frames()))
    thread.start()

    patient.close()
    thread.join(5)

    assert not thread.is_alive()
    assert heard == []
    assert source.is_closed


def test_a_closed_source_is_not_opened():
    source = FakeSource(["one"])
    patient = PatientSource(source, lambda note: None, NO_WAIT)

    patient.close()

    assert list(patient.frames()) == []
    assert source.opened == 0


def test_the_lost_and_the_returned_microphone_are_logged(caplog):
    source = FakeSource(["one", away()], ["two"])

    with caplog.at_level(logging.WARNING, logger="jarvia.voice.patient_source"):
        list(PatientSource(source, lambda note: None, NO_WAIT).frames())

    assert [record.getMessage() for record in caplog.records] == [
        "microphone_lost: The microphone Example Buds cannot be opened.",
        "microphone_back",
    ]

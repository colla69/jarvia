import threading

from fakes import FakeBrain
from jarvia.one_at_a_time_brain import OneAtATimeBrain
from jarvia.ports import NoticeSource

WAIT_SECONDS = 5


class HeldBrain:
    """A brain whose answer waits until the test lets it go on."""

    def __init__(self):
        self.answer_started = threading.Event()
        self.may_end = threading.Event()
        self.questions = []

    def ask(self, text):
        self.questions.append(text)
        self.answer_started.set()
        self.may_end.wait(WAIT_SECONDS)
        yield "done"


def test_ask_passes_the_answer_on():
    brain = OneAtATimeBrain(FakeBrain([["Hello", " there."]]))

    assert list(brain.ask("Hi")) == ["Hello", " there."]


def test_ask_quietly_asks_and_throws_the_answer_away():
    fake = FakeBrain([["done"]])

    assert OneAtATimeBrain(fake).ask_quietly("Refresh the board.") is True
    assert fake.questions == ["Refresh the board."]


def test_ask_quietly_returns_false_while_an_answer_runs():
    held = HeldBrain()
    brain = OneAtATimeBrain(held)
    owner = threading.Thread(target=lambda: list(brain.ask("How is the build?")))
    owner.start()
    held.answer_started.wait(WAIT_SECONDS)

    asked = brain.ask_quietly("Refresh the board.")

    held.may_end.set()
    owner.join(WAIT_SECONDS)
    assert asked is False
    assert held.questions == ["How is the build?"]


def test_the_owner_waits_while_a_quiet_question_runs():
    held = HeldBrain()
    brain = OneAtATimeBrain(held)
    quiet = threading.Thread(target=lambda: brain.ask_quietly("Refresh the board."))
    quiet.start()
    held.answer_started.wait(WAIT_SECONDS)
    owner_answer = []
    owner = threading.Thread(target=lambda: owner_answer.extend(brain.ask("How is the build?")))
    owner.start()

    owner.join(0.2)
    asked_while_held = list(held.questions)
    held.may_end.set()
    owner.join(WAIT_SECONDS)
    quiet.join(WAIT_SECONDS)

    assert asked_while_held == ["Refresh the board."]
    assert held.questions == ["Refresh the board.", "How is the build?"]
    assert owner_answer == ["done"]


def test_the_notices_of_the_brain_are_passed_on():
    class NoticeBrain(FakeBrain):
        def next_notice(self, timeout):
            return "Alpha is done."

    assert not isinstance(OneAtATimeBrain(FakeBrain([])), NoticeSource)
    brain = OneAtATimeBrain(NoticeBrain([]))
    assert isinstance(brain, NoticeSource)
    assert brain.next_notice(0) == "Alpha is done."


def test_the_first_answer_is_known():
    brain = OneAtATimeBrain(FakeBrain([["Hi."]]))
    assert brain.wait_for_first_answer(0) is False

    list(brain.ask("Run the survey."))

    assert brain.wait_for_first_answer(0) is True

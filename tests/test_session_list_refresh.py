import threading

from jarvia.one_at_a_time_brain import OneAtATimeBrain
from jarvia.session_list_refresh import SESSION_LIST_REQUEST, SessionListRefresh

WAIT_SECONDS = 5
# Short enough for a test; each round still waits for the one before.
SHORT_SECONDS = 0.01


class CountingBrain:
    """Answers each question with done, and tells when it has answered `wanted` of them."""

    def __init__(self, wanted=1, error=None):
        self.questions = []
        self._wanted = wanted
        self._error = error
        self.enough = threading.Event()

    def ask(self, text):
        self.questions.append(text)
        if len(self.questions) >= self._wanted:
            self.enough.set()
        if self._error is not None:
            raise self._error
        yield "done"


def _run_until_enough(brain, refresh):
    refresh.start()
    brain.enough.wait(WAIT_SECONDS)
    refresh.stop()


def test_the_session_list_is_asked_once_at_the_start_even_with_a_hidden_window():
    counting = CountingBrain()
    refresh = SessionListRefresh(
        OneAtATimeBrain(counting), 3600, lambda: False, after_opening=False
    )

    _run_until_enough(counting, refresh)

    assert counting.questions == [SESSION_LIST_REQUEST]


def test_the_session_list_is_not_asked_again_while_the_window_is_hidden():
    counting = CountingBrain()
    looks_at_the_window = threading.Event()

    def window_is_visible():
        looks_at_the_window.set()
        return False

    refresh = SessionListRefresh(
        OneAtATimeBrain(counting),
        SHORT_SECONDS,
        window_is_visible,
        after_opening=False,
        retry_seconds=SHORT_SECONDS,
    )
    refresh.start()
    looks_at_the_window.wait(WAIT_SECONDS)
    refresh.stop()

    assert looks_at_the_window.is_set()
    assert counting.questions == [SESSION_LIST_REQUEST]


def test_the_session_list_is_asked_again_while_the_window_is_visible():
    counting = CountingBrain(wanted=3)
    refresh = SessionListRefresh(
        OneAtATimeBrain(counting), SHORT_SECONDS, lambda: True, after_opening=False
    )

    _run_until_enough(counting, refresh)

    assert counting.questions[:3] == [SESSION_LIST_REQUEST] * 3


def test_a_busy_round_is_tried_again():
    counting = CountingBrain(wanted=2)
    brain = OneAtATimeBrain(counting)
    answer = brain.ask("How is the build?")
    # The owner's answer has begun, and it holds the brain until it is read to the end.
    next(answer)
    refresh = SessionListRefresh(
        brain, 3600, lambda: True, after_opening=False, retry_seconds=SHORT_SECONDS
    )
    refresh.start()
    threading.Event().wait(0.1)
    asked_while_busy = list(counting.questions)

    list(answer)
    counting.enough.wait(WAIT_SECONDS)
    refresh.stop()

    assert asked_while_busy == ["How is the build?"]
    assert counting.questions == ["How is the build?", SESSION_LIST_REQUEST]


def test_an_error_of_the_brain_is_logged_and_the_refresh_goes_on(caplog):
    counting = CountingBrain(wanted=2, error=RuntimeError("no helper"))
    refresh = SessionListRefresh(
        OneAtATimeBrain(counting), SHORT_SECONDS, lambda: True, after_opening=False
    )

    _run_until_enough(counting, refresh)

    assert counting.questions[:2] == [SESSION_LIST_REQUEST] * 2
    assert any("session_list_not_refreshed" in record.message for record in caplog.records)


def test_with_the_survey_the_first_round_waits_for_its_answer():
    counting = CountingBrain(wanted=2)
    brain = OneAtATimeBrain(counting)
    refresh = SessionListRefresh(brain, 3600, lambda: True, after_opening=True)
    refresh.start()
    threading.Event().wait(0.1)
    asked_before_the_survey = list(counting.questions)

    list(brain.ask("Run the survey."))
    counting.enough.wait(WAIT_SECONDS)
    refresh.stop()

    assert asked_before_the_survey == []
    assert counting.questions == ["Run the survey.", SESSION_LIST_REQUEST]

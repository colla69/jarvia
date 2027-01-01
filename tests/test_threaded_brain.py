from datetime import datetime

import pytest

from fakes import FakeBrain, FakeRouter
from jarvia.connection import split_forwarded_line
from jarvia.threaded_brain import CONTEXT_LINES, ThreadedBrain
from jarvia.threads import LineAuthor, add_line, lines_of


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "threads"


def said(folder, title):
    return [(line.author, line.text) for line in lines_of(folder, title, 50)]


def ask(brain, text):
    return "".join(brain.ask(text))


def test_the_brain_gets_the_last_lines_of_the_thread_before_the_line(folder):
    add_line(
        folder, "mail", LineAuthor.NOTICE, "Two new mails from Ada.", datetime(2030, 5, 1, 10, 2)
    )
    add_line(
        folder, "mail", LineAuthor.OWNER, "Read me the first one.", datetime(2030, 5, 1, 10, 3)
    )
    add_line(
        folder, "mail", LineAuthor.JARVIA, "Ada asks for the figures.", datetime(2030, 5, 1, 10, 3)
    )
    router = FakeRouter()
    router.thread_titles = ["mail"]
    inner = FakeBrain([["Sent."]])

    ask(ThreadedBrain(inner, folder, router.choose_thread), "Answer her that Friday works.")

    assert inner.questions == [
        "[thread: mail]\n"
        "10:02 notice: Two new mails from Ada.\n"
        "10:03 you: Read me the first one.\n"
        "10:03 Jarvia: Ada asks for the figures.\n"
        "[now]\n"
        "Answer her that Friday works."
    ]
    assert router.thread_questions == [("Answer her that Friday works.", ["mail"])]


def test_the_brain_gets_only_the_last_eight_lines(folder):
    for number in range(CONTEXT_LINES + 2):
        add_line(folder, "general", LineAuthor.OWNER, f"line {number}")
    inner = FakeBrain([["Yes."]])

    ask(ThreadedBrain(inner, folder), "and now?")

    assert "line 1\n" not in inner.questions[0]
    assert "line 2\n" in inner.questions[0]


def test_the_brain_gets_the_bare_line_for_an_empty_thread(folder):
    inner = FakeBrain([["Hello."]])

    ask(ThreadedBrain(inner, folder), "Good morning.")

    assert inner.questions == ["Good morning."]


def test_the_line_and_the_answer_are_in_the_thread_afterwards(folder):
    router = FakeRouter()
    router.thread_titles = ["holiday plan"]
    brain = ThreadedBrain(FakeBrain([["Two weeks ", "in May."]]), folder, router.choose_thread)

    assert ask(brain, "How long is the holiday?") == "Two weeks in May."

    assert said(folder, "holiday plan") == [
        (LineAuthor.OWNER, "How long is the holiday?"),
        (LineAuthor.JARVIA, "Two weeks in May."),
    ]


def test_a_failed_answer_is_not_filed(folder):
    brain = ThreadedBrain(FakeBrain([["Half ", RuntimeError("gone")]]), folder)

    with pytest.raises(RuntimeError):
        ask(brain, "What time is it?")

    assert said(folder, "general") == [(LineAuthor.OWNER, "What time is it?")]


def test_a_connected_line_goes_to_the_session_thread_without_a_question(folder):
    router = FakeRouter()
    inner = FakeBrain([["Sent."]])
    brain = ThreadedBrain(inner, folder, router.choose_thread, split_forwarded_line)

    ask(brain, "[to session alpha] Run the tests.")

    assert router.thread_questions == []
    assert inner.questions == ["[to session alpha] Run the tests."]
    assert said(folder, "session alpha") == [
        (LineAuthor.OWNER, "Run the tests."),
        (LineAuthor.JARVIA, "Sent."),
    ]


def test_a_store_error_does_not_stop_the_line(tmp_path):
    # A file where the folder of the threads should be.
    blocked_folder = tmp_path / "threads"
    blocked_folder.write_text("not a folder")
    inner = FakeBrain([["Fine."]])

    assert ask(ThreadedBrain(inner, blocked_folder), "How are you?") == "Fine."

    assert inner.questions == ["How are you?"]


def test_without_a_router_every_line_goes_to_general(folder):
    brain = ThreadedBrain(FakeBrain([["Mail read."], ["Alpha runs."]]), folder)

    ask(brain, "Read me the mail from Ada.")
    ask(brain, "What does alpha do?")

    assert [text for _, text in said(folder, "general")] == [
        "Read me the mail from Ada.",
        "Mail read.",
        "What does alpha do?",
        "Alpha runs.",
    ]


def test_the_opening_is_not_filed(folder):
    inner = FakeBrain([["Survey done."]])
    brain = ThreadedBrain(inner, folder, unfiled_requests=("Run the survey.",))

    ask(brain, "Run the survey.")

    assert inner.questions == ["Run the survey."]
    assert not folder.exists()


def test_three_lines_of_mixed_talk_reach_the_helper_by_context(folder):
    router = FakeRouter()
    router.thread_titles = ["mail", "session alpha", "mail"]
    inner = FakeBrain([["Ada asks for the figures."], ["Alpha runs the tests."], ["Sent."]])
    brain = ThreadedBrain(inner, folder, router.choose_thread)

    ask(brain, "Read me the mail from Ada.")
    ask(brain, "What does alpha do?")
    ask(brain, "Answer her that Friday works.")

    third_question = inner.questions[2]
    assert third_question.startswith("[thread: mail]\n")
    assert "you: Read me the mail from Ada." in third_question
    assert "What does alpha do?" not in third_question
    assert [text for _, text in said(folder, "session alpha")] == [
        "What does alpha do?",
        "Alpha runs the tests.",
    ]

from datetime import datetime

import pytest

from jarvia.thread_choice import (
    THREADS_SHOWN,
    choosable_titles,
    parse_thread_choice,
    thread_prompt,
    thread_question,
)
from jarvia.threads import LineAuthor, TalkLine, Thread, ThreadLine

TITLES = ["mail", "session alpha", "holiday plan"]


def a_thread(title: str, text: str) -> Thread:
    return Thread(title, ThreadLine(datetime(2030, 5, 1, 10, 2), LineAuthor.NOTICE, text), 1)


def test_parse_thread_choice_takes_a_title_from_the_list():
    assert parse_thread_choice('{"thread": "Session Alpha"}', TITLES) == "session alpha"
    assert parse_thread_choice(' {"thread": "mail"}\n', TITLES) == "mail"


def test_parse_thread_choice_takes_a_new_title():
    assert parse_thread_choice('{"thread": "new", "title": "garden party"}', TITLES) == (
        "garden party"
    )


@pytest.mark.parametrize(
    "answer",
    [
        "the mail thread",
        '["mail"]',
        '{"thread": 3}',
        '{"thread": "tax return"}',
        '{"thread": "new"}',
        '{"thread": "new", "title": "session x"}',
        '{"thread": "new", "title": "session"}',
        '{"thread": "new", "title": "mail"}',
        '{"thread": "new", "title": "updates"}',
        '{"thread": "new", "title": "Holiday Plan"}',
        '{"thread": "new", "title": "one two three four five"}',
        '{"thread": "new", "title": ""}',
        '{"thread": "general"}',
    ],
)
def test_parse_thread_choice_falls_back_to_general(answer):
    assert parse_thread_choice(answer, TITLES) == "general"


def test_the_question_shows_the_newest_threads_and_the_line():
    question = thread_question("Answer her.", [a_thread("session alpha", "alpha is done.")])

    assert question == (
        "Threads:\n"
        "- session alpha: alpha is done.\n"
        "- mail: (no lines yet)\n"
        "- updates: (no lines yet)\n"
        "Line: Answer her."
    )


def test_the_question_shows_at_most_twelve_threads():
    many = [a_thread(f"topic {number}", "a line") for number in range(THREADS_SHOWN + 3)]

    question = thread_question("hello", many)

    assert "topic 11" in question
    assert "topic 12" not in question
    assert "topic 12" not in choosable_titles(many)


def test_the_mail_can_be_chosen_before_its_first_line():
    assert parse_thread_choice('{"thread": "mail"}', choosable_titles([])) == "mail"


def a_talk_line(title: str, author: LineAuthor, text: str, minute: int) -> TalkLine:
    return TalkLine(title, ThreadLine(datetime(2030, 5, 1, 10, minute), author, text))


def test_the_question_shows_the_last_four_lines_of_the_talk_in_order_of_time():
    talk = [
        a_talk_line("mail", LineAuthor.OWNER, "Read me the mail.", 1),
        a_talk_line("mail", LineAuthor.JARVIA, "Ada asks for the figures.", 1),
        a_talk_line("printer access", LineAuthor.OWNER, "Can you reach the printer?", 16),
        a_talk_line("printer access", LineAuthor.JARVIA, "Yes, it is online.", 16),
        a_talk_line("printer access", LineAuthor.OWNER, "No thanks. One thing though.", 17),
    ]

    question = thread_question("Where is the answer to my question?", [], talk)

    assert question.endswith(
        "Talk so far:\n"
        "- [mail] Jarvia: Ada asks for the figures.\n"
        "- [printer access] owner: Can you reach the printer?\n"
        "- [printer access] Jarvia: Yes, it is online.\n"
        "- [printer access] owner: No thanks. One thing though.\n"
        "Line: Where is the answer to my question?"
    )


def test_the_question_without_talk_has_no_talk_part():
    assert "Talk so far:" not in thread_question("hello", [], [])


def test_the_prompt_sends_a_line_that_points_back_to_the_topic_of_the_moment():
    prompt = thread_prompt()

    assert '"my question"' in prompt
    assert "When you are unsure, pick the thread of the newest line of the talk." in prompt
    assert 'When you are unsure, pick "general"' not in prompt


def test_the_prompt_names_the_three_answers():
    prompt = thread_prompt()

    assert '{"thread": "new", "title": "holiday plan"}' in prompt
    assert '{"thread": "general"}' in prompt
    assert '"session "' in prompt

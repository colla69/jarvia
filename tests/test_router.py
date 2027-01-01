import pytest

from jarvia.router import ROUTES, Route, parse_route, router_prompt, router_question

SESSION_NAMES = ["alpha", "beta-two"]


@pytest.mark.parametrize(
    ("answer", "route"),
    [
        ('{"route": "session", "argument": ""}', Route("session")),
        ('{"route": "back", "argument": ""}', Route("back")),
        ('{"route": "jarvia"}', Route("jarvia")),
        ('  {"route": "back", "argument": ""}\n', Route("back")),
        ('{"route": "connect", "argument": "alpha"}', Route("connect", "alpha")),
        ('{"route": "connect", "argument": "Beta Two"}', Route("connect", "beta-two")),
    ],
)
def test_a_readable_answer_gives_its_route(answer, route):
    assert parse_route(answer, SESSION_NAMES) == route


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "back",
        '{"route": "back"',
        '["back"]',
        '{"route": "sing", "argument": ""}',
        '{"route": "back", "argument": 3}',
        '{"route": "connect", "argument": "gamma"}',
        '{"route": "connect", "argument": ""}',
    ],
)
def test_an_answer_of_no_use_gives_the_session(answer):
    assert parse_route(answer, SESSION_NAMES) == Route("session")


def test_a_connect_that_fits_two_sessions_gives_the_session():
    answer = '{"route": "connect", "argument": "beta two"}'

    assert parse_route(answer, ["beta-two", "beta_two"]) == Route("session")


def test_the_prompt_names_each_route_with_its_examples():
    prompt = router_prompt()

    for route in ROUTES:
        assert f'"{route.name}"' in prompt
        for example in route.examples:
            assert example in prompt


def test_the_question_names_the_connected_session_the_sessions_and_the_line():
    question = router_question("run the tests again", "alpha", SESSION_NAMES)

    assert question == (
        "Connected session: alpha\nSessions: alpha, beta-two\nLine: run the tests again"
    )

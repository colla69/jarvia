"""Where a line of the owner goes while they are connected to a session.

A small model reads each line and picks one of the routes in `ROUTES`. A new route is one new
row there and one handler in `jarvia.connection_reflex`. The same model also picks the thread
of a line; `jarvia.thread_choice` holds that question.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from jarvia.sessions import same_name
from jarvia.threads import TalkLine, Thread

SESSION = "session"
BACK = "back"
CONNECT = "connect"
JARVIA = "jarvia"


@dataclass(frozen=True)
class Route:
    """The route of one line. Only `connect` has an argument: the name of the session."""

    name: str
    argument: str = ""


@dataclass(frozen=True)
class RouteDescription:
    name: str
    meaning: str
    examples: tuple[str, ...]


ROUTES = (
    RouteDescription(
        SESSION, "the line is meant for the connected session", ("run the tests again",)
    ),
    RouteDescription(BACK, "end the connection", ("go back to Jarvia", "that is all for alpha")),
    RouteDescription(
        CONNECT,
        "connect to another session; the argument is its name as in the list of sessions",
        ("now connect me to beta",),
    ),
    RouteDescription(
        JARVIA,
        "this one line is for Jarvia itself; the connection stays",
        ("Jarvia, how late is it?",),
    ),
)

# When the model is unsure, late or unreadable, the line goes on to the session.
FALLBACK_ROUTE = Route(SESSION)


class Router(Protocol):
    def route(self, line: str, connected_to: str, session_names: Sequence[str]) -> Route:
        """The route of `line`, said while connected to `connected_to`."""
        ...

    def choose_thread(
        self, line: str, threads: Sequence[Thread], talk: Sequence[TalkLine] = ()
    ) -> str:
        """The title of the thread that `line` belongs to, after the newest lines in `talk`."""
        ...


def router_prompt() -> str:
    """The system prompt of the model, built from `ROUTES`."""
    route_lines = [
        f'- "{route.name}": {route.meaning}. Examples: '
        + ", ".join(f'"{example}"' for example in route.examples)
        for route in ROUTES
    ]
    return "\n".join(
        [
            "You sort the lines that the owner says to a voice assistant called Jarvia.",
            "The owner is connected to one Claude Code session. Pick where the line goes:",
            *route_lines,
            "The owner uses their own words; none of the examples is a fixed phrase.",
            f'When you are unsure, pick "{SESSION}".',
            "Answer with one line of JSON and nothing else, such as",
            '{"route": "connect", "argument": "beta"}. The argument is empty for the other routes.',
        ]
    )


def router_question(line: str, connected_to: str, session_names: Sequence[str]) -> str:
    """The message to the model for one line."""
    return "\n".join(
        [
            f"Connected session: {connected_to}",
            f"Sessions: {', '.join(session_names)}",
            f"Line: {line}",
        ]
    )


def parse_route(answer: str, session_names: Sequence[str]) -> Route:
    """The route in the model's answer, or `FALLBACK_ROUTE` if the answer is of no use.

    A `connect` gets the session name exactly as in `session_names`, and only when the
    argument fits exactly one of them.

    Example:
        parse_route('{"route": "connect", "argument": "Beta"}', ["alpha", "beta"])
        # Route("connect", "beta")
    """
    try:
        content = json.loads(answer.strip())
    except json.JSONDecodeError:
        return FALLBACK_ROUTE
    if not isinstance(content, dict):
        return FALLBACK_ROUTE
    name = content.get("route")
    argument = content.get("argument", "")
    if name not in {route.name for route in ROUTES} or not isinstance(argument, str):
        return FALLBACK_ROUTE
    if name != CONNECT:
        return Route(name)
    matches = [session_name for session_name in session_names if same_name(session_name, argument)]
    if len(matches) != 1:
        return FALLBACK_ROUTE
    return Route(CONNECT, matches[0])

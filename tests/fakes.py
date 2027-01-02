"""Stand-ins for the ears, the brain and the mouth, so tests need no hardware and no `claude`."""

import queue
from collections.abc import Iterator

from jarvia.mood import Mood
from jarvia.router import Route
from jarvia.screen_control import ScreenArea


class FakeNoticeSource:
    """Hands out the given notices one by one, then those that a test adds with `add`."""

    # An empty source answers sooner than asked, so a test never waits for a real timeout.
    LONGEST_WAIT_SECONDS = 0.01

    def __init__(self, notices: list[str]) -> None:
        self._waiting_notices: queue.Queue[str] = queue.Queue()
        for notice in notices:
            self.add(notice)

    def add(self, notice: str) -> None:
        self._waiting_notices.put(notice)

    def next_notice(self, timeout: float) -> str | None:
        try:
            return self._waiting_notices.get(timeout=min(timeout, self.LONGEST_WAIT_SECONDS))
        except queue.Empty:
            return None


class FakeListener:
    """Hears the given utterances one by one, then reports that there is no more input."""

    def __init__(self, utterances: list[str]) -> None:
        self._remaining_utterances = list(utterances)

    def next_utterance(self) -> str | None:
        if not self._remaining_utterances:
            return None
        return self._remaining_utterances.pop(0)


class FakeSpeaker:
    """Keeps what it was asked to say in `spoken`, and the mood of each text in `moods`."""

    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.moods: list[Mood] = []

    def say(self, text: str, mood: Mood = Mood.PLAIN) -> None:
        self.spoken.append(text)
        self.moods.append(mood)


class FakeBrain:
    """Gives one prepared answer per question.

    An answer is a list of text pieces. An exception in that list is raised at its place.
    With a speaker, `spoken_before_each_piece` holds what that speaker had already said at
    the moment the brain yielded each piece.
    """

    def __init__(
        self, answers: list[list[str | Exception]], speaker: FakeSpeaker | None = None
    ) -> None:
        self._remaining_answers = list(answers)
        self._speaker = speaker
        self.questions: list[str] = []
        self.spoken_before_each_piece: list[list[str]] = []
        self.is_closed = False

    def close(self) -> None:
        self.is_closed = True

    def ask(self, text: str) -> Iterator[str]:
        self.questions.append(text)
        for piece in self._remaining_answers.pop(0):
            if isinstance(piece, Exception):
                raise piece
            if self._speaker is not None:
                self.spoken_before_each_piece.append(list(self._speaker.spoken))
            yield piece


class FakeRouter:
    """Gives the prepared routes one by one, then `session`. Keeps each question in `questions`.

    Each thread question gets the next of `thread_titles`, and is kept in `thread_questions`.
    """

    def __init__(self, routes=()) -> None:
        # A test may change the list before the routes are asked for.
        self.routes = list(routes)
        self.questions: list[tuple[str, str, list[str]]] = []
        self.thread_titles: list[str] = []
        self.thread_questions: list[tuple[str, list[str]]] = []
        self.thread_talks: list[list] = []
        self.is_started = False
        self.is_closed = False

    def start(self) -> None:
        self.is_started = True

    def close(self) -> None:
        self.is_closed = True

    def route(self, line, connected_to, session_names):
        self.questions.append((line, connected_to, list(session_names)))
        if not self.routes:
            return Route("session")
        return self.routes.pop(0)

    def choose_thread(self, line, threads, talk=()):
        """The prepared thread titles one by one, then `general`."""
        self.thread_questions.append((line, [thread.title for thread in threads]))
        self.thread_talks.append(list(talk))
        if not self.thread_titles:
            return "general"
        return self.thread_titles.pop(0)


class FakeClock:
    """Shows the time in `now`, which a test moves forward by hand."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


LEFT_SCREEN = ScreenArea(left=0, top=0, width=1920, height=1080)
RIGHT_SCREEN = ScreenArea(left=1920, top=0, width=2560, height=1440)


class FakeDesktop:
    """A desktop with two screens that records what it is asked to do."""

    def __init__(self):
        self.actions = []

    def screens(self):
        return [LEFT_SCREEN, RIGHT_SCREEN]

    def save_picture(self, screen, picture_file):
        picture_file.write_text("a picture")
        self.actions.append(("picture", screen))

    def click(self, point, button, times):
        self.actions.append(("click", point, button, times))

    def scroll(self, point, notches_down):
        self.actions.append(("scroll", point, notches_down))

    def press_together(self, key_names):
        self.actions.append(("keys", key_names))

    def paste(self, text, paste_keys):
        self.actions.append(("paste", text, paste_keys))

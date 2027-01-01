"""What the tray icon and the window show, in plain Python without Qt."""

from enum import Enum

OWNER_NAME = "You"
LONGEST_NOTIFICATION = 200


class DeskState(Enum):
    IDLE = "idle"
    THINKING = "thinking"
    SPEAKING = "speaking"
    LISTENING = "listening"
    UNREAD = "unread"
    FAILED = "failed"


STATE_DESCRIPTIONS = {
    DeskState.IDLE: "waiting for you",
    DeskState.THINKING: "thinking",
    DeskState.SPEAKING: "answering",
    DeskState.LISTENING: "listening",
    DeskState.UNREAD: "said something while the window was hidden",
    DeskState.FAILED: "the brain could not be started or died",
}


class DeskStatus:
    """Follows the conversation and tells which state the tray icon shows.

    A failed brain wins over listening, listening wins over an unread line, and an unread line
    wins over the phase of the answer. Listening means that the microphone records an
    utterance. Sending a new line clears the failure, because the brain gets another try.

    Example:
        status = DeskStatus()
        status.owner_sent()
        status.state  # DeskState.THINKING
    """

    def __init__(self) -> None:
        self._phase = DeskState.IDLE
        self._has_unread = False
        self._has_failed = False
        self._is_listening = False

    @property
    def state(self) -> DeskState:
        if self._has_failed:
            return DeskState.FAILED
        if self._is_listening:
            return DeskState.LISTENING
        if self._has_unread:
            return DeskState.UNREAD
        return self._phase

    def owner_sent(self) -> None:
        self._phase = DeskState.THINKING
        self._has_failed = False

    def jarvia_said(self, window_is_visible: bool) -> None:
        if self._phase == DeskState.THINKING:
            self._phase = DeskState.SPEAKING
        if not window_is_visible:
            self._has_unread = True

    def owner_awaited(self) -> None:
        self._phase = DeskState.IDLE

    def window_opened(self) -> None:
        self._has_unread = False

    def brain_failed(self) -> None:
        self._has_failed = True

    def listening_started(self) -> None:
        self._is_listening = True

    def listening_ended(self) -> None:
        self._is_listening = False


class Transcript:
    """The lines of the conversation view, with an empty line between two blocks.

    A block is the lines of one speaker in a row. Jarvia's next line starts a new block once
    the conversation waits for the owner again, so a notice stands apart from the answer.

    Example:
        transcript = Transcript("Jarvia")
        transcript.add_owner_line("How is the build?")
        transcript.add_jarvia_line("It is done.")
        transcript.lines  # ["You: How is the build?", "", "Jarvia: It is done."]
    """

    def __init__(self, name: str) -> None:
        self._name = name
        self._lines: list[str] = []
        self._last_speaker: str | None = None
        self._block_is_closed = False

    @property
    def lines(self) -> list[str]:
        return list(self._lines)

    def add_owner_line(self, text: str, session_name: str | None = None) -> None:
        """Add the owner's line. A line to a connected session reads `You to NAME: ...`."""
        speaker = OWNER_NAME if session_name is None else f"{OWNER_NAME} to {session_name}"
        self._add_line(speaker, text)

    def add_jarvia_line(self, text: str) -> None:
        self._add_line(self._name, text)

    def close_block(self) -> None:
        self._block_is_closed = True

    def _add_line(self, speaker: str, text: str) -> None:
        starts_a_new_block = self._block_is_closed or speaker != self._last_speaker
        if self._lines and starts_a_new_block:
            self._lines.append("")
        self._lines.append(f"{speaker}: {text}")
        self._last_speaker = speaker
        self._block_is_closed = False


def notification_text(text: str) -> str:
    """The text cut to the length of a desktop notification."""
    if len(text) <= LONGEST_NOTIFICATION:
        return text
    return text[: LONGEST_NOTIFICATION - 1] + "…"

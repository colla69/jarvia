"""Hears an utterance while the owner still speaks, so that the text shows as it grows."""

from collections.abc import Callable

from jarvia.voice.audio_source import Sound
from jarvia.voice.transcriber import Transcriber


class LiveHearing:
    """Turns the sound so far into text each time the utterance grew, and keeps that text.

    It is also the `Transcriber` of the finished utterance: the recorder hands over all the
    speech before the utterance ends, so the kept text is the whole text, and no sound is
    heard twice at the end.

    Example:
        live_hearing = LiveHearing(transcriber, on_text_grew=print)
        recorder = UtteranceRecorder(
            source, detector, 1.0, renew_seconds=1.0,
            on_utterance_grew=live_hearing.utterance_grew,
        )
        listener = MicrophoneListener(recorder.utterances(), live_hearing)
    """

    def __init__(self, transcriber: Transcriber, on_text_grew: Callable[[str], None]) -> None:
        self._transcriber = transcriber
        self._on_text_grew = on_text_grew
        self._text_so_far = ""

    def utterance_grew(self, sound_so_far: Sound) -> None:
        self._text_so_far = self._transcriber.transcribe(sound_so_far).strip()
        if self._text_so_far:
            self._on_text_grew(self._text_so_far)

    def transcribe(self, sound: Sound) -> str:
        """Return the text of the utterance that just ended, and forget it."""
        text = self._text_so_far
        self._text_so_far = ""
        return text

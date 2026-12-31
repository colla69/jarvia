"""The ears as a `Listener`: each utterance of the microphone, turned into text."""

from collections.abc import Iterable

from jarvia.voice.audio_source import Sound
from jarvia.voice.transcriber import Transcriber


class MicrophoneListener:
    """Takes the next utterance from the recorder, and returns its text.

    An utterance whose text is empty is skipped. When the recorder has no more utterances,
    `next_utterance` returns None. An error of the recorder or the transcriber goes to the
    caller.

    Example:
        listener = MicrophoneListener(recorder.utterances(), transcriber)
        text = listener.next_utterance()
    """

    def __init__(self, utterances: Iterable[Sound], transcriber: Transcriber) -> None:
        self._utterances = iter(utterances)
        self._transcriber = transcriber

    def next_utterance(self) -> str | None:
        for sound in self._utterances:
            text = self._transcriber.transcribe(sound).strip()
            if text:
                return text
        return None

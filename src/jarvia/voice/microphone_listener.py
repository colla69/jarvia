"""The ears as a `Listener`: each utterance of the microphone, turned into text."""

import threading
from collections.abc import Callable, Iterable

from jarvia.voice.audio_source import Sound
from jarvia.voice.transcriber import Transcriber


class MicrophoneListener:
    """Takes the next utterance from the recorder, and returns its text.

    An utterance whose text is empty gives an empty text, so that the caller can write it
    down. When the recorder has no more utterances,
    `next_utterance` returns None. An error of the recorder or the transcriber goes to the
    caller. After `stop`, which closes the source of the sound, `next_utterance` returns None.

    Example:
        listener = MicrophoneListener(recorder.utterances(), transcriber, microphone.close)
        text = listener.next_utterance()
        listener.stop()  # from another thread
    """

    def __init__(
        self,
        utterances: Iterable[Sound],
        transcriber: Transcriber,
        close_source: Callable[[], None] = lambda: None,
    ) -> None:
        self._utterances = iter(utterances)
        self._transcriber = transcriber
        self._close_source = close_source
        self._stopped = threading.Event()

    def next_utterance(self) -> str | None:
        for sound in self._utterances:
            if self._stopped.is_set():
                return None
            text = self._transcriber.transcribe(sound).strip()
            if not self._stopped.is_set():
                return text
        return None

    def stop(self) -> None:
        """Can be called from any thread."""
        self._stopped.set()
        self._close_source()

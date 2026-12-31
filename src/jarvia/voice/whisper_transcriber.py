"""Turns speech into text with whisper.cpp, on this machine."""

from collections.abc import Callable
from functools import cached_property
from pathlib import Path

import numpy
from pywhispercpp.model import Model

from jarvia.settings.hearing import HearingConfig
from jarvia.voice.heard_text import clean_heard_text
from jarvia.voice.transcriber import SAMPLES_PER_SECOND
from jarvia.voice.whisper_model_file import ensure_model_file

MODELS_FOLDER_NAME = "models"

Hear = Callable[[numpy.ndarray], str]
LoadModel = Callable[[Path, str, str], Hear]


def load_whisper(model_file: Path, language: str, initial_prompt: str) -> Hear:
    """Load the model and return the function that turns sound into raw text."""
    model = Model(
        str(model_file),
        language=language,
        initial_prompt=initial_prompt,
        # whisper.cpp would write its progress and its log into the chat screen.
        print_progress=False,
        redirect_whispercpp_logs_to=None,
    )

    def hear(sound: numpy.ndarray) -> str:
        return " ".join(segment.text for segment in model.transcribe(sound))

    return hear


class WhisperTranscriber:
    """A `Transcriber` that fetches and loads its model at the first utterance and keeps it.

    Example:
        transcriber = WhisperTranscriber(
            config.section(HearingConfig), helper_folder() / MODELS_FOLDER_NAME, announce=print
        )
        text = transcriber.transcribe(sound)
    """

    def __init__(
        self,
        config: HearingConfig,
        models_folder: Path,
        announce: Callable[[str], None],
        load_model: LoadModel = load_whisper,
    ) -> None:
        self._config = config
        self._models_folder = models_folder
        self._announce = announce
        self._load_model = load_model

    def transcribe(self, sound: numpy.ndarray) -> str:
        if not numpy.issubdtype(sound.dtype, numpy.floating):
            raise ValueError(f"the sound must be decimal numbers from -1 to 1, not {sound.dtype}")
        raw_text = self._hear(sound.astype(numpy.float32))
        return clean_heard_text(raw_text, sound_seconds=len(sound) / SAMPLES_PER_SECOND)

    @cached_property
    def _hear(self) -> Hear:
        model_file = ensure_model_file(self._config.model, self._models_folder, self._announce)
        return self._load_model(model_file, self._config.language, ", ".join(self._config.hints))

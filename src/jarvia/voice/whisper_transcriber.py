"""Turns speech into text with whisper.cpp, on this machine."""

import logging
import time
from collections.abc import Callable
from functools import cached_property
from pathlib import Path

import numpy

from jarvia.settings.hearing import HearingConfig
from jarvia.voice.audio_source import SAMPLE_RATE, Sound
from jarvia.voice.engine_libraries import (
    engine_library_folder,
    load_engine_libraries,
    load_library_for_everyone,
)
from jarvia.voice.heard_text import clean_heard_text
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.whisper_model_file import ensure_model_file
from jarvia.voice.whisper_processor import ensure_processor_runs_whisper

logger = logging.getLogger(__name__)

# whisper.cpp wants decimal numbers from -1 to 1, and this is the loudest 16-bit sample.
_LOUDEST_SAMPLE = 32_768

# GGML_LOG_LEVEL_ERROR in whisper.cpp
_ENGINE_ERROR_LEVEL = 4

Hear = Callable[[numpy.ndarray], str]
LoadModel = Callable[[Path, str, str], Hear]


def load_whisper(model_file: Path, language: str, initial_prompt: str) -> Hear:
    """Load the model and return the function that turns sound into raw text."""
    # Not at the top of the file: no code of the engine may run before the processor is checked.
    load_engine_libraries(engine_library_folder(), load_library_for_everyone)
    from _pywhispercpp import whisper_log_set
    from pywhispercpp.model import Model

    problems: list[str] = []

    def keep_problem(level: int, line: str) -> None:
        if level == _ENGINE_ERROR_LEVEL:
            problems.append(line.strip())

    # Without this, whisper.cpp writes its log into the chat screen at each transcription.
    whisper_log_set(keep_problem)
    try:
        model = Model(
            str(model_file),
            language=language,
            initial_prompt=initial_prompt,
            print_progress=False,
            redirect_whispercpp_logs_to=None,
        )
    except RuntimeError as error:
        raise TranscriberError(
            f"The speech model {model_file} cannot be loaded: {error}. "
            "Delete the file, and Jarvia fetches it again."
        ) from error

    def hear(sound: numpy.ndarray) -> str:
        problems.clear()
        segments = model.transcribe(sound)
        # `pywhispercpp` drops the error code, so a failure would look like silence.
        if problems and not segments:
            raise TranscriberError(f"whisper could not transcribe the sound: {problems[-1]}")
        return " ".join(segment.text for segment in segments)

    return hear


class WhisperTranscriber:
    """A `Transcriber` that fetches and loads its model at the first utterance and keeps it.

    Example:
        transcriber = WhisperTranscriber(
            config.section(HearingConfig), models_folder(), announce=print
        )
        text = transcriber.transcribe(sound)
    """

    def __init__(
        self,
        config: HearingConfig,
        models_folder: Path,
        announce: Callable[[str], None],
        load_model: LoadModel = load_whisper,
        check_processor: Callable[[], None] = ensure_processor_runs_whisper,
    ) -> None:
        self._config = config
        self._models_folder = models_folder
        self._announce = announce
        self._load_model = load_model
        self._check_processor = check_processor

    def load(self) -> None:
        """Fetch and load the model now, so that a problem shows before the first utterance."""
        _ = self._hear

    def transcribe(self, sound: Sound) -> str:
        if sound.dtype != numpy.int16:
            raise ValueError(f"the sound must be in whole numbers of 16 bits, not {sound.dtype}")
        sound_seconds = len(sound) / SAMPLE_RATE
        # The first use loads the model, and that is not a part of the measured time.
        hear = self._hear
        started_at = time.perf_counter()
        raw_text = hear(sound.astype(numpy.float32) / _LOUDEST_SAMPLE)
        logger.info(
            "speech_transcribed: %.1f seconds for %.1f seconds of sound with the model %s",
            time.perf_counter() - started_at,
            sound_seconds,
            self._config.model,
        )
        return clean_heard_text(raw_text, sound_seconds)

    @cached_property
    def _hear(self) -> Hear:
        self._check_processor()
        model_file = ensure_model_file(self._config.model, self._models_folder, self._announce)
        return self._load_model(model_file, self._config.language, ", ".join(self._config.hints))

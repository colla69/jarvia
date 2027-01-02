"""Measures how fast an engine makes a short answer, with several chunks at the same time."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from jarvia.mood import Mood
from jarvia.voice.speech_engine import SpeechEngine, SpokenSound


@dataclass(frozen=True)
class SynthesisTimes:
    """The seconds from the start until a chunk is ready, and the seconds of speech made."""

    first_chunk_seconds: float
    all_chunks_seconds: float
    speech_seconds: float


def measure_synthesis(
    engine: SpeechEngine,
    sentences: list[str],
    chunks_at_once: int,
    clock: Callable[[], float] = time.monotonic,
) -> SynthesisTimes:
    """Make the sound of each sentence, up to `chunks_at_once` at the same time, and play none.

        times = measure_synthesis(engine, ["One.", "Two.", "Three."], chunks_at_once=2)
        print(times.first_chunk_seconds)
    """
    started = clock()
    with ThreadPoolExecutor(max_workers=chunks_at_once) as pool:
        made = [pool.submit(_sounds_of, engine, sentence) for sentence in sentences]
        made[0].result()
        first_chunk_at = clock()
        sounds = [sound for chunk in made for sound in chunk.result()]
        all_chunks_at = clock()
    speech_seconds = sum(len(sound.samples) / sound.sample_rate for sound in sounds)
    return SynthesisTimes(
        first_chunk_seconds=first_chunk_at - started,
        all_chunks_seconds=all_chunks_at - started,
        speech_seconds=speech_seconds,
    )


def _sounds_of(engine: SpeechEngine, sentence: str) -> list[SpokenSound]:
    return list(engine.synthesize(sentence, Mood.PLAIN))

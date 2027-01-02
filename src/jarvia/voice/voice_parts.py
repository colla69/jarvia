"""Builds the real ears and the real mouth from the settings."""

from collections.abc import Callable
from dataclasses import dataclass

from jarvia.config import Config
from jarvia.settings.ears import EarsConfig
from jarvia.settings.hearing import HearingConfig
from jarvia.settings.mouth import MouthConfig
from jarvia.voice.audio_sink import SoundDeviceSink
from jarvia.voice.audio_source import SAMPLE_RATE
from jarvia.voice.live_hearing import LiveHearing
from jarvia.voice.microphone import Microphone
from jarvia.voice.microphone_listener import MicrophoneListener
from jarvia.voice.model_files import ModelFileError, models_folder
from jarvia.voice.patient_source import PatientSource
from jarvia.voice.piper_engine import (
    MOOD_VOICES,
    PLAIN_VOICE_FOR_EVERY_MOOD,
    PiperEngine,
    VoiceMissing,
    ensure_voice,
    threads_for_each_chunk,
)
from jarvia.voice.silence_watch import SilenceWatch
from jarvia.voice.silero_detector import SileroDetector
from jarvia.voice.sound_level import LevelReportingSource
from jarvia.voice.sound_library import PortAudioMissing
from jarvia.voice.spoken_speaker import SpokenSpeaker
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.utterance_recorder import UtteranceRecorder
from jarvia.voice.whisper_transcriber import WhisperTranscriber


class VoicePartFailed(Exception):
    """Neither speaking nor hearing can start. The message names both problems."""


# The problems that stop one part from starting. Any other problem is a bug, and it shows.
PART_PROBLEMS = (ModelFileError, VoiceMissing, PortAudioMissing, TranscriberError)
# Speech of this length without a break is the owner, not a cough or a click.
LASTING_SPEECH_SECONDS = 0.5


@dataclass(frozen=True)
class VoiceParts:
    """The parts that started. A part that did not start is `None`, and its problem says why."""

    listener: MicrophoneListener | None
    mouth: SpokenSpeaker | None
    listener_problem: str | None = None
    mouth_problem: str | None = None


def build_voice_parts(
    config: Config,
    announce: Callable[[str], None],
    *,
    on_utterance_started: Callable[[], None] = lambda: None,
    on_utterance_ended: Callable[[], None] = lambda: None,
    on_heard_so_far: Callable[[str], None] = lambda text: None,
    on_sound_level: Callable[[float], None] = lambda level: None,
    on_microphone_line: Callable[[str], None] = lambda line: None,
    on_speech_lasted: Callable[[], None] = lambda: None,
) -> VoiceParts:
    """Fetch and load each model now, so that a problem shows at the start.

    The mouth comes first, so that Jarvia can speak while the larger hearing model is still
    fetched. A part that cannot start is `None`, and the other part still starts. Raise
    `VoicePartFailed` only if neither part can start.

    `announce` gets a line before each model that is fetched, and later a line when the
    microphone is lost and one when it is back. `on_heard_so_far` gets the text of an
    utterance while the owner still speaks, each time it was renewed. `on_sound_level`
    gets the loudness of the microphone from 0.0 to 1.0, a few times a second.
    `on_microphone_line` gets a line when the microphone sends only silence, and one when
    its sound is back. `on_speech_lasted` is called when the owner has spoken for
    `LASTING_SPEECH_SECONDS` without a break. The microphone opens only at the first
    `next_utterance`. While it cannot be opened, the listener tries again every few seconds.

        parts = build_voice_parts(config, print)
        if parts.mouth is not None:
            parts.mouth.say("Ready.")
        if parts.listener is not None:
            heard = parts.listener.next_utterance()
    """
    mouth, mouth_problem = None, None
    try:
        mouth = build_mouth(config.section(MouthConfig), announce)
    except PART_PROBLEMS as error:
        mouth_problem = str(error)
    listener, listener_problem = None, None
    try:
        listener = _listener(
            config,
            announce,
            on_utterance_started,
            on_utterance_ended,
            on_heard_so_far,
            on_sound_level,
            on_microphone_line,
            on_speech_lasted,
        )
    except PART_PROBLEMS as error:
        listener_problem = str(error)
    if mouth is None and listener is None:
        raise VoicePartFailed(
            f"Speaking does not work: {mouth_problem} Hearing does not work: {listener_problem}"
        )
    return VoiceParts(
        listener=listener,
        mouth=mouth,
        listener_problem=listener_problem,
        mouth_problem=mouth_problem,
    )


def _listener(
    config: Config,
    announce: Callable[[str], None],
    on_utterance_started: Callable[[], None],
    on_utterance_ended: Callable[[], None],
    on_heard_so_far: Callable[[str], None],
    on_sound_level: Callable[[float], None],
    on_microphone_line: Callable[[str], None],
    on_speech_lasted: Callable[[], None],
) -> MicrophoneListener:
    ears = config.section(EarsConfig)
    transcriber = WhisperTranscriber(config.section(HearingConfig), models_folder(), announce)
    transcriber.load()
    live_hearing = LiveHearing(transcriber, on_heard_so_far)
    microphone = _microphone(ears.device, announce, on_microphone_line)
    recorder = UtteranceRecorder(
        LevelReportingSource(microphone, on_sound_level),
        SileroDetector(),
        ears.pause_seconds,
        renew_seconds=ears.renew_seconds,
        on_utterance_grew=live_hearing.utterance_grew,
        on_utterance_started=on_utterance_started,
        on_utterance_ended=on_utterance_ended,
        lasting_speech_seconds=LASTING_SPEECH_SECONDS,
        on_speech_lasted=on_speech_lasted,
    )
    return MicrophoneListener(recorder.utterances(), live_hearing, microphone.close)


def _microphone(
    device: str, announce: Callable[[str], None], on_microphone_line: Callable[[str], None]
) -> PatientSource:
    watched_microphone = SilenceWatch(Microphone(device), on_microphone_line, SAMPLE_RATE)
    return PatientSource(watched_microphone, announce)


def build_mouth(mouth: MouthConfig, announce: Callable[[str], None]) -> SpokenSpeaker:
    """The mouth alone, without the ears. A problem of `PART_PROBLEMS` stops it.

    mouth = build_mouth(config.section(MouthConfig), print)
    """
    engine = build_speech_engine(mouth, announce, mouth.parallel_chunks)
    return SpokenSpeaker(
        engine, SoundDeviceSink(mouth.device), parallel_chunks=mouth.parallel_chunks
    )


def build_speech_engine(
    mouth: MouthConfig, announce: Callable[[str], None], parallel_chunks: int
) -> PiperEngine:
    """The voice of the settings, ready to make `parallel_chunks` chunks at the same time.

    The processor cores are divided between the chunks. A problem of `PART_PROBLEMS` stops it.

        engine = build_speech_engine(config.section(MouthConfig), print, parallel_chunks=2)
    """
    mood_voices = MOOD_VOICES if mouth.moods else PLAIN_VOICE_FOR_EVERY_MOOD
    return PiperEngine(
        ensure_voice(mouth.voice, announce),
        mouth.speed,
        mood_voices,
        threads=threads_for_each_chunk(parallel_chunks),
    )

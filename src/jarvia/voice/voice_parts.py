"""Builds the real ears and the real mouth from the settings."""

from collections.abc import Callable
from dataclasses import dataclass

from jarvia.config import Config
from jarvia.settings.ears import EarsConfig
from jarvia.settings.hearing import HearingConfig
from jarvia.settings.mouth import MouthConfig
from jarvia.voice.audio_sink import SoundDeviceSink
from jarvia.voice.microphone import Microphone
from jarvia.voice.microphone_listener import MicrophoneListener
from jarvia.voice.model_files import ModelFileError, models_folder
from jarvia.voice.piper_engine import PiperEngine, VoiceMissing, ensure_voice
from jarvia.voice.silero_detector import SileroDetector
from jarvia.voice.sound_library import PortAudioMissing
from jarvia.voice.spoken_speaker import SpokenSpeaker
from jarvia.voice.transcriber import TranscriberError
from jarvia.voice.utterance_recorder import UtteranceRecorder
from jarvia.voice.whisper_transcriber import WhisperTranscriber


class VoicePartFailed(Exception):
    """A part of the voice cannot start. The message names the part and the problem."""


@dataclass(frozen=True)
class VoiceParts:
    listener: MicrophoneListener
    mouth: SpokenSpeaker


def build_voice_parts(
    config: Config,
    announce: Callable[[str], None],
    *,
    on_utterance_started: Callable[[], None] = lambda: None,
    on_utterance_ended: Callable[[], None] = lambda: None,
) -> VoiceParts:
    """Fetch and load each model now, so that a problem shows at the start.

    `announce` gets a line before each model that is fetched. The microphone opens only at
    the first `next_utterance`, which raises `AudioSourceError` if it cannot. Raise
    `VoicePartFailed` if another part cannot start.

        parts = build_voice_parts(config, print)
        parts.mouth.say("Ready.")
        heard = parts.listener.next_utterance()
    """
    try:
        return VoiceParts(
            listener=_listener(config, announce, on_utterance_started, on_utterance_ended),
            mouth=_mouth(config.section(MouthConfig), announce),
        )
    except (ModelFileError, VoiceMissing, PortAudioMissing, TranscriberError) as error:
        raise VoicePartFailed(str(error)) from error


def _listener(
    config: Config,
    announce: Callable[[str], None],
    on_utterance_started: Callable[[], None],
    on_utterance_ended: Callable[[], None],
) -> MicrophoneListener:
    ears = config.section(EarsConfig)
    transcriber = WhisperTranscriber(config.section(HearingConfig), models_folder(), announce)
    transcriber.load()
    recorder = UtteranceRecorder(
        Microphone(ears.device),
        SileroDetector(),
        ears.pause_seconds,
        on_utterance_started=on_utterance_started,
        on_utterance_ended=on_utterance_ended,
    )
    return MicrophoneListener(recorder.utterances(), transcriber)


def _mouth(mouth: MouthConfig, announce: Callable[[str], None]) -> SpokenSpeaker:
    engine = PiperEngine(ensure_voice(mouth.voice, announce), mouth.speed)
    return SpokenSpeaker(engine, SoundDeviceSink(mouth.device))

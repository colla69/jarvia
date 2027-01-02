"""`jarvia voice`: tries the microphone and the mouth, and lists the sound devices."""

import argparse
import sys
import time

from jarvia.commands import EXIT_OK
from jarvia.commands._conversation import StartFailed, ready_start
from jarvia.commands._dependencies import Dependencies
from jarvia.commands._options import add_config_option
from jarvia.settings.character import CharacterConfig

EXIT_VOICE_ERROR = 1

TEST_SENTENCE = "This is {name}. Say one sentence, and I write down what I heard."
LISTENING_LINE = "Listening …"
MOUTH_FAILED_LINE = "The mouth does not work: {problem}"
HEARING_FAILED_LINE = "The hearing does not work: {problem}"
SYSTEM_DEVICE_HINT = (
    'Put a name into ears.device or mouth.device, with the "system:" in front. '
    "Only Jarvia moves; the system default stays."
)


def register(subcommands: argparse._SubParsersAction) -> None:
    parser = subcommands.add_parser("voice", help="try the voice, or list the sound devices")
    actions = parser.add_subparsers(dest="action", title="actions")
    testing = actions.add_parser(
        "test", help="speak one sentence, then print what the microphone heard"
    )
    add_config_option(testing)
    actions.add_parser("devices", help="list the sound inputs and outputs by name")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    if arguments.action is None:
        arguments.print_jarvia_help()
        return EXIT_OK
    if arguments.action == "devices":
        return _list_devices()
    return _test_the_voice(arguments)


def _list_devices() -> int:
    # Not at the top of the file: every command module loads at each start of `jarvia`.
    from jarvia.voice.sound_library import PortAudioMissing, sound_devices
    from jarvia.voice.system_devices import system_devices

    try:
        devices = sound_devices()
    except PortAudioMissing as error:
        print(error, file=sys.stderr)
        return EXIT_VOICE_ERROR
    lines = ["Inputs:", *_indented(devices.inputs), "Outputs:", *_indented(devices.outputs)]
    lines += _system_device_lines(system_devices())
    print("\n".join(lines))
    return EXIT_OK


def _system_device_lines(devices) -> list[str]:
    """The sources and sinks of the sound system on Linux, or nothing when there are none."""
    from jarvia.voice.system_devices import SYSTEM_DEVICE_PREFIX

    lines = []
    if devices.inputs:
        lines += ["Inputs of the sound system:"]
        lines += _indented([SYSTEM_DEVICE_PREFIX + name for name in devices.inputs])
    if devices.outputs:
        lines += ["Outputs of the sound system:"]
        lines += _indented([SYSTEM_DEVICE_PREFIX + name for name in devices.outputs])
    if lines:
        lines += [SYSTEM_DEVICE_HINT]
    return lines


def _indented(names: list[str]) -> list[str]:
    return [f"  {name}" for name in names] or ["  (none)"]


def _test_the_voice(arguments: argparse.Namespace) -> int:
    from jarvia.voice.audio_source import AudioSourceError
    from jarvia.voice.transcriber import TranscriberError
    from jarvia.voice.voice_parts import VoicePartFailed, build_voice_parts

    try:
        start = ready_start(arguments.config)
    except StartFailed as failure:
        print(failure.message, end="", file=sys.stderr)
        return failure.exit_code
    config = start.config
    utterance_ended_at = time.monotonic()

    def note_the_end() -> None:
        nonlocal utterance_ended_at
        utterance_ended_at = time.monotonic()

    try:
        parts = build_voice_parts(config, print, on_utterance_ended=note_the_end)
    except VoicePartFailed as error:
        print(error, file=sys.stderr)
        return EXIT_VOICE_ERROR
    sentence = TEST_SENTENCE.format(name=config.section(CharacterConfig).name)
    print(sentence)
    speaking_works = _say_or_tell_why_not(parts.mouth, parts.mouth_problem, sentence)
    if parts.listener is None:
        print(HEARING_FAILED_LINE.format(problem=parts.listener_problem), file=sys.stderr)
        return EXIT_VOICE_ERROR
    print(LISTENING_LINE, flush=True)
    try:
        heard = parts.listener.next_utterance()
        # An utterance without text, such as a noise, is no answer to the test.
        while heard == "":
            heard = parts.listener.next_utterance()
    except (AudioSourceError, TranscriberError) as error:
        print(error, file=sys.stderr)
        return EXIT_VOICE_ERROR
    hearing_seconds = time.monotonic() - utterance_ended_at
    print(f"Heard: {heard}" if heard else "Heard nothing.")
    print(f"Hearing took {hearing_seconds:.1f} seconds.")
    return EXIT_OK if speaking_works else EXIT_VOICE_ERROR


def _say_or_tell_why_not(mouth, mouth_problem: str | None, sentence: str) -> bool:
    """Speak the sentence, or print why the mouth cannot. Return whether it spoke."""
    if mouth is None:
        print(MOUTH_FAILED_LINE.format(problem=mouth_problem), file=sys.stderr)
        return False
    # The output device opens only with the first sound, and a wrong device name fails there
    # with an error of the sound library. The test still goes on to try the microphone.
    try:
        mouth.say(sentence)
    except Exception as error:
        print(MOUTH_FAILED_LINE.format(problem=error), file=sys.stderr)
        return False
    return True

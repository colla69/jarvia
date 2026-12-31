"""Loads `sounddevice`, which the microphone and the speakers share."""

from dataclasses import dataclass
from types import ModuleType


class PortAudioMissing(Exception):
    """`sounddevice` cannot load the PortAudio library. The message names the package."""


def load_sounddevice() -> ModuleType:
    """Import `sounddevice`, or raise `PortAudioMissing`.

    sounddevice = load_sounddevice()
    """
    # Not at the top of a file: on Linux this import fails without the PortAudio library, and
    # every part of Jarvia that needs no sound must work there too.
    try:
        import sounddevice
    except OSError as error:
        raise PortAudioMissing(
            "Sound needs the PortAudio library. Install the package libportaudio2, "
            "or portaudio on some systems."
        ) from error
    return sounddevice


@dataclass(frozen=True)
class SoundDevices:
    """The names of the devices that record sound, and of those that play it."""

    inputs: list[str]
    outputs: list[str]


def sound_devices() -> SoundDevices:
    """Ask the system for its sound devices, or raise `PortAudioMissing`.

    devices = sound_devices()
    devices.inputs  # ["Built-in Microphone", "Headset"]
    """
    devices = load_sounddevice().query_devices()
    return SoundDevices(
        inputs=[device["name"] for device in devices if device["max_input_channels"] > 0],
        outputs=[device["name"] for device in devices if device["max_output_channels"] > 0],
    )

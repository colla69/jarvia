"""Loads `sounddevice`, which the microphone and the speakers share."""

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

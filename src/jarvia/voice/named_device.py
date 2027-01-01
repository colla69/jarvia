"""Turns the device name from the settings into the device that PortAudio opens.

Called each time a stream opens, so that a headset that connects later is found then.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from types import ModuleType

from jarvia.voice.system_device_search import system_inputs_named, system_outputs_named
from jarvia.voice.system_devices import (
    PORTAUDIO_DEVICE_OF_THE_SOUND_SYSTEM,
    environment_for_input,
    environment_for_output,
    is_system_device,
    system_device_name,
)


@dataclass(frozen=True)
class ChosenDevice:
    """`portaudio_device` is None for the system default. `shown_name` is empty then."""

    portaudio_device: str | None
    shown_name: str
    # Set in Jarvia's own process before the stream opens. It moves only Jarvia's stream.
    environment: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class _Kind:
    portaudio_kind: str
    word: str
    names_in_the_system: Callable[[str], list[str]]
    environment_for: Callable[[str], dict[str, str]]


def choose_input(wanted: str, sounddevice: ModuleType) -> ChosenDevice:
    """The microphone that `wanted` names. Raise `ValueError` when no single one fits.

    chosen = choose_input("Example Buds", sounddevice)
    os.environ.update(chosen.environment)
    sounddevice.InputStream(device=chosen.portaudio_device, ...)
    """
    kind = _Kind("input", "microphone", system_inputs_named, environment_for_input)
    return _choose(wanted, kind, sounddevice)


def choose_output(wanted: str, sounddevice: ModuleType) -> ChosenDevice:
    """The sound output that `wanted` names. Raise `ValueError` when no single one fits."""
    kind = _Kind("output", "sound output", system_outputs_named, environment_for_output)
    return _choose(wanted, kind, sounddevice)


def _choose(wanted: str, kind: _Kind, sounddevice: ModuleType) -> ChosenDevice:
    if not wanted:
        return ChosenDevice(portaudio_device=None, shown_name="")
    if is_system_device(wanted):
        return _device_of_the_sound_system(system_device_name(wanted), kind)
    try:
        name = sounddevice.query_devices(wanted, kind.portaudio_kind)["name"]
    except ValueError:
        # PortAudio does not know the name. On Linux, the sound system may know it.
        return _device_found_in_the_sound_system(wanted, kind)
    return ChosenDevice(portaudio_device=wanted, shown_name=name)


def _device_found_in_the_sound_system(wanted: str, kind: _Kind) -> ChosenDevice:
    fitting_names = kind.names_in_the_system(wanted)
    if not fitting_names:
        # Never the default device in its place: that may be the speakers of the room.
        raise ValueError(f"no {kind.word} has a name like {wanted!r}. Is it connected?")
    if len(fitting_names) > 1:
        raise ValueError(
            f"several {kind.word}s have a name like {wanted!r}: {', '.join(fitting_names)}"
        )
    return _device_of_the_sound_system(fitting_names[0], kind)


def _device_of_the_sound_system(system_name: str, kind: _Kind) -> ChosenDevice:
    return ChosenDevice(
        portaudio_device=PORTAUDIO_DEVICE_OF_THE_SOUND_SYSTEM,
        shown_name=system_name,
        environment=kind.environment_for(system_name),
    )

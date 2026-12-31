"""The sources and sinks of the sound system on Linux, such as PipeWire or PulseAudio.

On Linux, PortAudio lists only a few devices, such as `pulse` and `default`, so a USB or
Bluetooth microphone has no name there. The PortAudio device `pulse` reads `PULSE_SOURCE` and
`PULSE_SINK` when a stream opens. Setting them in Jarvia's own process moves only Jarvia's
streams; the system default and other programs stay as they are.
"""

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass

RunCommand = Callable[[list[str]], subprocess.CompletedProcess[str]]

SYSTEM_DEVICE_PREFIX = "system:"
PORTAUDIO_DEVICE_OF_THE_SOUND_SYSTEM = "pulse"
_MONITOR_SUFFIX = ".monitor"
_INPUT_VARIABLE = "PULSE_SOURCE"
_OUTPUT_VARIABLE = "PULSE_SINK"
# Only Jarvia's own streams use them. A program that Jarvia starts must follow the system default.
VARIABLES_FOR_JARVIA_ONLY = (_INPUT_VARIABLE, _OUTPUT_VARIABLE)


@dataclass(frozen=True)
class SystemDevices:
    inputs: list[str]
    outputs: list[str]


def run_system_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False
    )


def system_devices(run: RunCommand = run_system_command) -> SystemDevices:
    """The sources and sinks of the sound system, or two empty lists where there is none."""
    if sys.platform != "linux":
        return SystemDevices(inputs=[], outputs=[])
    sources = _names_listed_by_pactl("sources", run)
    sinks = _names_listed_by_pactl("sinks", run)
    inputs = [name for name in sources if not name.endswith(_MONITOR_SUFFIX)]
    return SystemDevices(inputs=inputs, outputs=sinks)


def is_system_device(name: str) -> bool:
    return name.startswith(SYSTEM_DEVICE_PREFIX)


def system_device_name(name: str) -> str:
    return name.removeprefix(SYSTEM_DEVICE_PREFIX)


def environment_for_input(name: str) -> dict[str, str]:
    return {_INPUT_VARIABLE: system_device_name(name)}


def environment_for_output(name: str) -> dict[str, str]:
    return {_OUTPUT_VARIABLE: system_device_name(name)}


def _names_listed_by_pactl(kind: str, run: RunCommand) -> list[str]:
    """The second column of `pactl list <kind> short`, or nothing when `pactl` fails."""
    try:
        result = run(["pactl", "list", kind, "short"])
    except OSError:
        return []
    if result.returncode != 0:
        return []
    names = []
    for line in result.stdout.splitlines():
        columns = line.split()
        if len(columns) >= 2:
            names.append(columns[1])
    return names

"""Finds a source or sink of the sound system on Linux by the name that the owner knows.

A Bluetooth headset is known to the owner as "Example Buds", and to the sound system as
`bluez_input.00_00_00_00_00_01.0`. Both names fit.
"""

import json
import sys

from jarvia.voice.system_devices import RunCommand, run_system_command

_MONITOR_SUFFIX = ".monitor"


def system_inputs_named(wanted: str, run: RunCommand = run_system_command) -> list[str]:
    """The system names of the sources whose name or description holds `wanted`.

    system_inputs_named("Example Buds")  # ["bluez_input.00_00_00_00_00_01.0"]
    """
    sources = _system_names_that_fit(wanted, "sources", run)
    return [name for name in sources if not name.endswith(_MONITOR_SUFFIX)]


def system_outputs_named(wanted: str, run: RunCommand = run_system_command) -> list[str]:
    """The system names of the sinks whose name or description holds `wanted`."""
    return _system_names_that_fit(wanted, "sinks", run)


def _system_names_that_fit(wanted: str, kind: str, run: RunCommand) -> list[str]:
    wanted_in_lower_case = wanted.lower()
    fitting_names = []
    for device in _devices_listed_by_pactl(kind, run):
        name = str(device.get("name", ""))
        description = str(device.get("description", ""))
        if name and wanted_in_lower_case in f"{name}\n{description}".lower():
            fitting_names.append(name)
    return fitting_names


def _devices_listed_by_pactl(kind: str, run: RunCommand) -> list[dict]:
    """What `pactl --format=json list <kind>` lists, or nothing where it does not work."""
    if sys.platform != "linux":
        return []
    try:
        result = run(["pactl", "--format=json", "list", kind])
    except OSError:
        return []
    if result.returncode != 0:
        return []
    try:
        listed = json.loads(result.stdout)
    except ValueError:
        return []
    if not isinstance(listed, list):
        return []
    return [device for device in listed if isinstance(device, dict)]

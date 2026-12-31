import subprocess

from jarvia.voice.system_devices import (
    SystemDevices,
    environment_for_input,
    environment_for_output,
    is_system_device,
    system_device_name,
    system_devices,
)

SOURCES = (
    "51\talsa_output.pci-Example_Speakers.analog-stereo.monitor\tPipeWire\ts32le 2ch 48000Hz\tIDLE\n"
    "52\talsa_input.usb-Example_Mic.mono-fallback\tPipeWire\ts16le 1ch 48000Hz\tSUSPENDED\n"
    "60\tbluez_input.00_00_00_00_00_01.0\tPipeWire\tfloat32le 1ch 16000Hz\tIDLE\n"
)
SINKS = "51\talsa_output.pci-Example_Speakers.analog-stereo\tPipeWire\ts32le 2ch 48000Hz\tIDLE\n"


def fake_pactl(outputs, returncode=0):
    calls = []

    def run(command):
        calls.append(command)
        kind = command[2]
        return subprocess.CompletedProcess(command, returncode, stdout=outputs.get(kind, ""))

    run.calls = calls
    return run


def test_lists_the_sources_without_monitors_and_the_sinks(monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")
    run = fake_pactl({"sources": SOURCES, "sinks": SINKS})

    assert system_devices(run) == SystemDevices(
        inputs=["alsa_input.usb-Example_Mic.mono-fallback", "bluez_input.00_00_00_00_00_01.0"],
        outputs=["alsa_output.pci-Example_Speakers.analog-stereo"],
    )
    assert run.calls == [["pactl", "list", "sources", "short"], ["pactl", "list", "sinks", "short"]]


def test_a_failing_pactl_gives_two_empty_lists(monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")
    run = fake_pactl({"sources": SOURCES, "sinks": SINKS}, returncode=1)

    assert system_devices(run) == SystemDevices(inputs=[], outputs=[])


def test_a_missing_pactl_gives_two_empty_lists(monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")

    def missing(command):
        raise FileNotFoundError("pactl")

    assert system_devices(missing) == SystemDevices(inputs=[], outputs=[])


def test_another_system_gives_two_empty_lists_without_running_pactl(monkeypatch):
    monkeypatch.setattr("sys.platform", "darwin")
    run = fake_pactl({"sources": SOURCES, "sinks": SINKS})

    assert system_devices(run) == SystemDevices(inputs=[], outputs=[])
    assert run.calls == []


def test_a_system_device_is_a_name_with_the_prefix():
    assert is_system_device("system:alsa_input.usb-Example_Mic.mono-fallback")
    assert not is_system_device("Desk headset")
    assert not is_system_device("")


def test_the_system_name_is_the_name_without_the_prefix():
    assert system_device_name("system:bluez_input.x") == "bluez_input.x"


def test_the_environment_names_the_source_or_the_sink():
    assert environment_for_input("system:mic") == {"PULSE_SOURCE": "mic"}
    assert environment_for_output("system:speakers") == {"PULSE_SINK": "speakers"}

import json
import subprocess

import pytest

from jarvia.voice.system_device_search import system_inputs_named, system_outputs_named

SOURCES = [
    {"name": "alsa_output.pci-Example_Speakers.monitor", "description": "Monitor of Example Buds"},
    {"name": "alsa_input.usb-Example_Mic.mono-fallback", "description": "Example Mic Mono"},
    {"name": "bluez_input.00_00_00_00_00_01.0", "description": "Example Buds"},
]
SINKS = [
    {"name": "alsa_output.pci-Example_Speakers", "description": "Example Speakers"},
    {"name": "bluez_output.00_00_00_00_00_01.1", "description": "Example Buds"},
]


def fake_pactl(stdout, returncode=0):
    def run(command):
        run.calls.append(command)
        return subprocess.CompletedProcess(command, returncode, stdout=stdout)

    run.calls = []
    return run


@pytest.fixture(autouse=True)
def on_linux(monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")


def test_finds_a_source_by_the_name_that_the_owner_sees_but_no_monitor():
    run = fake_pactl(json.dumps(SOURCES))

    assert system_inputs_named("example buds", run) == ["bluez_input.00_00_00_00_00_01.0"]
    assert run.calls == [["pactl", "--format=json", "list", "sources"]]


def test_finds_a_sink_by_a_part_of_its_system_name():
    run = fake_pactl(json.dumps(SINKS))

    assert system_outputs_named("bluez_output", run) == ["bluez_output.00_00_00_00_00_01.1"]
    assert run.calls == [["pactl", "--format=json", "list", "sinks"]]


def test_gives_every_device_that_fits():
    run = fake_pactl(json.dumps(SINKS))

    assert system_outputs_named("Example", run) == [
        "alsa_output.pci-Example_Speakers",
        "bluez_output.00_00_00_00_00_01.1",
    ]


def test_a_device_that_is_not_connected_is_not_found():
    assert system_inputs_named("Other Headset", fake_pactl(json.dumps(SOURCES))) == []


@pytest.mark.parametrize("stdout", ["", "not json", '{"name": "Example Buds"}', '["Example Buds"]'])
def test_an_answer_that_is_no_list_of_devices_finds_nothing(stdout):
    assert system_inputs_named("Example Buds", fake_pactl(stdout)) == []


def test_a_failing_pactl_finds_nothing():
    assert system_inputs_named("Example Buds", fake_pactl(json.dumps(SOURCES), 1)) == []


def test_a_missing_pactl_finds_nothing():
    def missing(command):
        raise FileNotFoundError("pactl")

    assert system_inputs_named("Example Buds", missing) == []


def test_another_system_finds_nothing_without_running_pactl(monkeypatch):
    monkeypatch.setattr("sys.platform", "darwin")
    run = fake_pactl(json.dumps(SOURCES))

    assert system_inputs_named("Example Buds", run) == []
    assert run.calls == []

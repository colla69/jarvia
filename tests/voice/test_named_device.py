import pytest

from jarvia.voice import named_device
from jarvia.voice.named_device import ChosenDevice, choose_input, choose_output


class FakeSoundLibrary:
    """Knows the devices of PortAudio by their full name only."""

    def __init__(self, *known_names):
        self._known_names = known_names
        self.asked_kinds = []

    def query_devices(self, device, kind):
        self.asked_kinds.append(kind)
        if device not in self._known_names:
            raise ValueError(f"No {kind} device matching {device!r}")
        return {"name": f"{device} (hw:2,0)"}


def system_with(monkeypatch, *, inputs=(), outputs=()):
    monkeypatch.setattr(named_device, "system_inputs_named", lambda wanted: list(inputs))
    monkeypatch.setattr(named_device, "system_outputs_named", lambda wanted: list(outputs))


def test_no_name_is_the_default_device_of_the_system():
    library = FakeSoundLibrary()

    assert choose_input("", library) == ChosenDevice(portaudio_device=None, shown_name="")
    assert library.asked_kinds == []


def test_a_name_that_portaudio_knows_is_opened_by_that_name(monkeypatch):
    system_with(monkeypatch, inputs=["bluez_input.00_00_00_00_00_01.0"])
    library = FakeSoundLibrary("USB Mic")

    assert choose_input("USB Mic", library) == ChosenDevice(
        portaudio_device="USB Mic", shown_name="USB Mic (hw:2,0)"
    )
    assert library.asked_kinds == ["input"]


def test_a_system_name_goes_through_the_sound_system_without_a_search():
    assert choose_output("system:alsa_output.pci-Example_Speakers", FakeSoundLibrary()) == (
        ChosenDevice(
            portaudio_device="pulse",
            shown_name="alsa_output.pci-Example_Speakers",
            environment={"PULSE_SINK": "alsa_output.pci-Example_Speakers"},
        )
    )


def test_a_microphone_that_only_the_sound_system_knows_goes_through_it(monkeypatch):
    system_with(monkeypatch, inputs=["bluez_input.00_00_00_00_00_01.0"])

    assert choose_input("Example Buds", FakeSoundLibrary()) == ChosenDevice(
        portaudio_device="pulse",
        shown_name="bluez_input.00_00_00_00_00_01.0",
        environment={"PULSE_SOURCE": "bluez_input.00_00_00_00_00_01.0"},
    )


def test_an_output_that_only_the_sound_system_knows_goes_through_it(monkeypatch):
    system_with(monkeypatch, outputs=["bluez_output.00_00_00_00_00_01.1"])
    library = FakeSoundLibrary()

    assert choose_output("Example Buds", library) == ChosenDevice(
        portaudio_device="pulse",
        shown_name="bluez_output.00_00_00_00_00_01.1",
        environment={"PULSE_SINK": "bluez_output.00_00_00_00_00_01.1"},
    )
    assert library.asked_kinds == ["output"]


def test_a_name_that_nothing_knows_is_an_error_and_never_the_default_device(monkeypatch):
    system_with(monkeypatch)

    with pytest.raises(ValueError, match="no microphone has a name like 'Example Buds'"):
        choose_input("Example Buds", FakeSoundLibrary())
    with pytest.raises(ValueError, match="no sound output has a name like 'Example Buds'"):
        choose_output("Example Buds", FakeSoundLibrary())


def test_a_name_that_fits_several_devices_is_an_error_that_names_them(monkeypatch):
    system_with(monkeypatch, outputs=["bluez_output.first", "bluez_output.second"])

    with pytest.raises(ValueError, match="several sound outputs .* bluez_output.first, bluez_"):
        choose_output("bluez", FakeSoundLibrary())

import sys

from jarvia.voice.sound_library import SoundDevices, sound_devices


class FakeSoundDevice:
    @staticmethod
    def query_devices():
        return [
            {"name": "Built-in Microphone", "max_input_channels": 1, "max_output_channels": 0},
            {"name": "Headset", "max_input_channels": 1, "max_output_channels": 2},
            {"name": "Speakers", "max_input_channels": 0, "max_output_channels": 2},
        ]


def test_lists_the_inputs_and_the_outputs_by_name(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", FakeSoundDevice)

    assert sound_devices() == SoundDevices(
        inputs=["Built-in Microphone", "Headset"], outputs=["Headset", "Speakers"]
    )

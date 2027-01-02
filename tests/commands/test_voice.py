from jarvia.cli import main
from jarvia.mood import Mood
from jarvia.voice.audio_source import AudioSourceError
from jarvia.voice.piper_engine import VoiceMissing
from jarvia.voice.sound_library import PortAudioMissing, SoundDevices
from jarvia.voice.system_devices import SystemDevices
from jarvia.voice.voice_parts import VoicePartFailed
from voice.voice_fakes import FakeEngine


class FakeMouth:
    def __init__(self):
        self.said = []
        self.moods = []

    def say(self, text, mood=None):
        self.said.append(text)
        self.moods.append(mood)

    def stop(self):
        pass


class FakeListener:
    def __init__(self, heard, on_ended):
        self.heard = heard
        self.on_ended = on_ended

    def next_utterance(self):
        if isinstance(self.heard, Exception):
            raise self.heard
        self.on_ended()
        if isinstance(self.heard, list):
            return self.heard.pop(0)
        return self.heard


class FakeParts:
    def __init__(self, listener, mouth, listener_problem=None, mouth_problem=None):
        self.listener = listener
        self.mouth = mouth
        self.listener_problem = listener_problem
        self.mouth_problem = mouth_problem


def fake_voice_parts(monkeypatch, heard, *, listener_problem=None, mouth_problem=None):
    mouths = []

    def build(config, announce, *, on_utterance_ended):
        mouth = None if mouth_problem else FakeMouth()
        mouths.append(mouth)
        listener = None if listener_problem else FakeListener(heard, on_utterance_ended)
        return FakeParts(listener, mouth, listener_problem, mouth_problem)

    monkeypatch.setattr("jarvia.voice.voice_parts.build_voice_parts", build)
    return mouths


def fake_system_devices(monkeypatch, inputs=(), outputs=()):
    devices = SystemDevices(inputs=list(inputs), outputs=list(outputs))
    monkeypatch.setattr("jarvia.voice.system_devices.system_devices", lambda: devices)


def test_voice_devices_lists_the_inputs_and_outputs_by_name(monkeypatch, capsys):
    devices = SoundDevices(inputs=["Desk headset"], outputs=["Desk headset", "Speakers"])
    monkeypatch.setattr("jarvia.voice.sound_library.sound_devices", lambda: devices)
    fake_system_devices(monkeypatch)

    assert main(["voice", "devices"]) == 0

    assert capsys.readouterr().out == (
        "Inputs:\n  Desk headset\nOutputs:\n  Desk headset\n  Speakers\n"
    )


def test_voice_devices_also_lists_the_devices_of_the_sound_system(monkeypatch, capsys):
    devices = SoundDevices(inputs=["pulse"], outputs=["pulse"])
    monkeypatch.setattr("jarvia.voice.sound_library.sound_devices", lambda: devices)
    fake_system_devices(monkeypatch, inputs=["usb_mic"], outputs=["speakers", "bluez_headset"])

    assert main(["voice", "devices"]) == 0

    assert capsys.readouterr().out == (
        "Inputs:\n  pulse\nOutputs:\n  pulse\n"
        "Inputs of the sound system:\n  system:usb_mic\n"
        "Outputs of the sound system:\n  system:speakers\n  system:bluez_headset\n"
        'Put a name into ears.device or mouth.device, with the "system:" in front. '
        "Only Jarvia moves; the system default stays.\n"
    )


def test_voice_devices_says_none_when_there_is_no_device(monkeypatch, capsys):
    devices = SoundDevices(inputs=[], outputs=["Speakers"])
    monkeypatch.setattr("jarvia.voice.sound_library.sound_devices", lambda: devices)
    fake_system_devices(monkeypatch)

    assert main(["voice", "devices"]) == 0

    assert capsys.readouterr().out == "Inputs:\n  (none)\nOutputs:\n  Speakers\n"


def test_voice_devices_without_portaudio_fails_with_the_reason(monkeypatch, capsys):
    def missing():
        raise PortAudioMissing("PortAudio is missing.")

    monkeypatch.setattr("jarvia.voice.sound_library.sound_devices", missing)

    assert main(["voice", "devices"]) == 1

    assert "PortAudio is missing." in capsys.readouterr().err


def test_voice_test_speaks_a_sentence_and_prints_what_it_heard(config_path, monkeypatch, capsys):
    mouths = fake_voice_parts(monkeypatch, "The build is green.")

    assert main(["voice", "test"]) == 0

    output = capsys.readouterr().out
    assert mouths[0].said == ["This is Jarvia. Say one sentence, and I write down what I heard."]
    assert "Heard: The build is green." in output
    assert "Hearing took 0.0 seconds." in output


def test_voice_test_with_a_failing_output_device_says_why_and_still_listens(
    config_path, monkeypatch, capsys
):
    def say_into_a_missing_device(mouth, text):
        raise ValueError("No output device matching 'Gone headset'")

    fake_voice_parts(monkeypatch, "Can you hear me?")
    monkeypatch.setattr(FakeMouth, "say", say_into_a_missing_device)

    assert main(["voice", "test"]) == 1

    captured = capsys.readouterr()
    assert "The mouth does not work" in captured.err
    assert "Heard: Can you hear me?" in captured.out


def test_voice_test_waits_past_an_utterance_without_text(config_path, monkeypatch, capsys):
    fake_voice_parts(monkeypatch, ["", "The build is green."])

    assert main(["voice", "test"]) == 0

    assert "Heard: The build is green." in capsys.readouterr().out


def test_voice_test_says_when_it_heard_nothing(config_path, monkeypatch, capsys):
    fake_voice_parts(monkeypatch, None)

    assert main(["voice", "test"]) == 0

    assert "Heard nothing." in capsys.readouterr().out


def test_voice_test_with_a_failing_microphone_fails_with_the_reason(
    config_path, monkeypatch, capsys
):
    fake_voice_parts(monkeypatch, AudioSourceError("The microphone is gone."))

    assert main(["voice", "test"]) == 1

    assert "The microphone is gone." in capsys.readouterr().err


def test_voice_test_with_a_part_that_fails_at_start_fails_with_the_reason(
    config_path, monkeypatch, capsys
):
    def failing(config, announce, *, on_utterance_ended):
        raise VoicePartFailed("The voice model is missing.")

    monkeypatch.setattr("jarvia.voice.voice_parts.build_voice_parts", failing)

    assert main(["voice", "test"]) == 1

    assert "The voice model is missing." in capsys.readouterr().err


def test_voice_test_without_hearing_speaks_and_prints_the_hearing_problem(
    config_path, monkeypatch, capsys
):
    mouths = fake_voice_parts(monkeypatch, None, listener_problem="The speech model is broken.")

    assert main(["voice", "test"]) == 1

    captured = capsys.readouterr()
    assert mouths[0].said == ["This is Jarvia. Say one sentence, and I write down what I heard."]
    assert "The hearing does not work: The speech model is broken." in captured.err
    assert "Listening" not in captured.out


def test_voice_test_without_speaking_prints_the_problem_and_still_listens(
    config_path, monkeypatch, capsys
):
    fake_voice_parts(monkeypatch, "Can you hear me?", mouth_problem="The voice is missing.")

    assert main(["voice", "test"]) == 1

    captured = capsys.readouterr()
    assert "The mouth does not work: The voice is missing." in captured.err
    assert "Heard: Can you hear me?" in captured.out


def test_voice_without_an_action_prints_help(capsys):
    assert main(["voice"]) == 0

    assert "voice" in capsys.readouterr().out


def test_voice_moods_speaks_one_sentence_in_each_mood_and_names_it_first(
    config_path, monkeypatch, capsys
):
    mouth = FakeMouth()
    monkeypatch.setattr("jarvia.voice.voice_parts.build_mouth", lambda config, announce: mouth)

    assert main(["voice", "moods"]) == 0

    assert capsys.readouterr().out == "plain:\nlight:\ngrave:\nurgent:\n"
    assert mouth.moods == list(Mood)
    assert len(set(mouth.said)) == 1


def test_voice_moods_without_a_voice_prints_the_problem(config_path, monkeypatch, capsys):
    def missing(config, announce):
        raise VoiceMissing("The voice is missing.")

    monkeypatch.setattr("jarvia.voice.voice_parts.build_mouth", missing)

    assert main(["voice", "moods"]) == 1

    assert "The mouth does not work: The voice is missing." in capsys.readouterr().err


def test_voice_speed_prints_the_times_for_1_2_and_3_chunks_and_plays_nothing(
    config_path, monkeypatch, capsys
):
    engines = []

    def build_speech_engine(mouth, announce, parallel_chunks):
        engines.append(parallel_chunks)
        return FakeEngine()

    def no_sink(*arguments, **keyword_arguments):
        raise AssertionError("jarvia voice speed must play nothing")

    monkeypatch.setattr("jarvia.voice.voice_parts.build_speech_engine", build_speech_engine)
    monkeypatch.setattr("jarvia.voice.voice_parts.SoundDeviceSink", no_sink)

    assert main(["voice", "speed"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert engines == [1, 2, 3]
    for chunks, line in zip([1, 2, 3], lines, strict=False):
        assert line.startswith(f"{chunks} at a time: first chunk ready after ")
        assert "all chunks after" in line
        assert line.endswith(" s of speech.")
    assert "mouth.parallel_chunks" in lines[3]


def test_voice_speed_without_a_voice_prints_the_problem(config_path, monkeypatch, capsys):
    def missing(mouth, announce, parallel_chunks):
        raise VoiceMissing("The voice is missing.")

    monkeypatch.setattr("jarvia.voice.voice_parts.build_speech_engine", missing)

    assert main(["voice", "speed"]) == 1

    assert "The mouth does not work: The voice is missing." in capsys.readouterr().err

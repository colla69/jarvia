import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.voice import VoiceConfig


def test_the_voice_is_off_by_default(config_path):
    config_path.write_text("")

    assert load_config(config_path).section(VoiceConfig) == VoiceConfig(enabled=False)


def test_reads_whether_the_voice_is_on(config_path):
    config_path.write_text("[voice]\nenabled = true\n")

    assert load_config(config_path).section(VoiceConfig) == VoiceConfig(enabled=True)


@pytest.mark.parametrize(
    ("voice_line", "problem"),
    [
        ("on = true", "unknown key voice.on"),
        ('enabled = "yes"', "voice.enabled must be true or false"),
        ("enabled = 1", "voice.enabled must be true or false"),
    ],
)
def test_refuses_a_wrong_setting(config_path, voice_line, problem):
    config_path.write_text(f"[voice]\n{voice_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

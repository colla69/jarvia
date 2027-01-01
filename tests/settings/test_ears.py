import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.ears import EarsConfig


def test_reads_the_device_and_the_pause(config_path):
    config_path.write_text('[ears]\ndevice = "Headset"\npause_seconds = 1.5\nrenew_seconds = 0.5\n')

    assert load_config(config_path).section(EarsConfig) == EarsConfig("Headset", 1.5, 0.5)


@pytest.mark.parametrize("ears_section", ["", "[ears]\n", '[ears]\ndevice = " "\n'])
def test_the_default_is_the_device_of_the_system_and_a_short_pause(config_path, ears_section):
    config_path.write_text(ears_section)

    assert load_config(config_path).section(EarsConfig) == EarsConfig("", 1.0, 1.0)


@pytest.mark.parametrize(
    ("ears_line", "problem"),
    [
        ('microphone = "x"', "unknown key ears.microphone"),
        ("device = 3", "ears.device must be a text in quotes"),
        ('pause_seconds = "1"', "ears.pause_seconds must be a number"),
        ("pause_seconds = 0", "ears.pause_seconds must be a number of 0.1 or more"),
        ("pause_seconds = nan", "ears.pause_seconds must be a number"),
        ("pause_seconds = inf", "ears.pause_seconds must be 10 or less"),
        ("renew_seconds = 0", "ears.renew_seconds must be a number of 0.1 or more"),
        ("renew_seconds = 11", "ears.renew_seconds must be 10 or less"),
    ],
)
def test_a_wrong_ears_setting_is_an_error_that_names_the_key(config_path, ears_line, problem):
    config_path.write_text(f"[ears]\n{ears_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

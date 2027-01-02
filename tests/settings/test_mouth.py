import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.mouth import MouthConfig


def test_reads_the_mouth_settings(config_path):
    config_path.write_text('[mouth]\nvoice = "en_US-made-up"\nspeed = 0.9\ndevice = "Headset"\n')

    mouth = load_config(config_path).section(MouthConfig)

    assert mouth == MouthConfig(voice="en_US-made-up", speed=0.9, device="Headset")


@pytest.mark.parametrize("mouth_section", ["", "[mouth]\n"])
def test_the_mouth_settings_have_defaults(config_path, mouth_section):
    config_path.write_text(mouth_section)

    mouth = load_config(config_path).section(MouthConfig)

    assert mouth == MouthConfig(voice="en_GB-alan-medium", speed=1.15, device="", moods=True)


def test_the_moods_can_be_switched_off(config_path):
    config_path.write_text("[mouth]\nmoods = false\n")

    assert load_config(config_path).section(MouthConfig).moods is False


def test_the_chunks_made_at_the_same_time_default_to_1_and_can_be_set(config_path):
    config_path.write_text("")
    assert load_config(config_path).section(MouthConfig).parallel_chunks == 1

    config_path.write_text("[mouth]\nparallel_chunks = 3\n")
    assert load_config(config_path).section(MouthConfig).parallel_chunks == 3


@pytest.mark.parametrize(
    ("mouth_line", "problem"),
    [
        ("volume = 1", "unknown key mouth.volume"),
        ('voice = ""', "mouth.voice must not be empty"),
        ("voice = 3", "mouth.voice must be a text"),
        ('voice = "/some/project/my-voice"', "mouth.voice must be a name, not a path"),
        ('voice = "../my-voice"', "mouth.voice must be a name, not a path"),
        (r"voice = 'folder\my-voice'", "mouth.voice must be a name, not a path"),
        ("speed = 0", "mouth.speed must be a number above 0"),
        ("speed = -1", "mouth.speed must be a number above 0"),
        ('speed = "fast"', "mouth.speed must be a number above 0"),
        ("speed = true", "mouth.speed must be a number above 0"),
        ("speed = nan", "mouth.speed must be a number above 0"),
        ("device = 2", "mouth.device must be a text"),
        ('moods = "yes"', "mouth.moods must be true or false"),
        ("moods = 1", "mouth.moods must be true or false"),
        ("parallel_chunks = 0", "mouth.parallel_chunks must be a whole number from 1 to 4"),
        ("parallel_chunks = 5", "mouth.parallel_chunks must be a whole number from 1 to 4"),
        ("parallel_chunks = 1.5", "mouth.parallel_chunks must be a whole number from 1 to 4"),
        ('parallel_chunks = "2"', "mouth.parallel_chunks must be a whole number from 1 to 4"),
        ("parallel_chunks = true", "mouth.parallel_chunks must be a whole number from 1 to 4"),
    ],
)
def test_a_wrong_mouth_setting_is_an_error_that_names_the_key(config_path, mouth_line, problem):
    config_path.write_text(f"[mouth]\n{mouth_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

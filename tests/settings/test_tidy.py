import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.tidy import TidyConfig


@pytest.mark.parametrize("tidy_section", ["", "[tidy]\n"])
def test_the_defaults_are_on_sonnet_and_15_minutes(config_path, tidy_section):
    config_path.write_text(tidy_section)

    tidy = load_config(config_path).section(TidyConfig)

    assert tidy == TidyConfig(enabled=True, model="sonnet", every_minutes=15, timeout_seconds=120)


@pytest.mark.parametrize("every_minutes", ["0", "1441", '"15"', "true", "nan"])
def test_every_minutes_out_of_range_is_refused(config_path, every_minutes):
    config_path.write_text(f"[tidy]\nevery_minutes = {every_minutes}\n")

    with pytest.raises(ConfigError, match="tidy.every_minutes must be a number from 1 to 1440"):
        load_config(config_path)


def test_the_limits_of_both_numbers_are_allowed(config_path):
    config_path.write_text("[tidy]\nevery_minutes = 1440\ntimeout_seconds = 10\n")

    tidy = load_config(config_path).section(TidyConfig)

    assert (tidy.every_minutes, tidy.timeout_seconds) == (1440, 10)


@pytest.mark.parametrize(
    ("tidy_line", "problem"),
    [
        ("timeout_seconds = 601", "tidy.timeout_seconds must be a number from 10 to 600"),
        ('enabled = "yes"', "tidy.enabled must be true or false"),
        ('model = ""', "tidy.model must not be empty"),
    ],
)
def test_a_wrong_tidy_setting_is_refused(config_path, tidy_line, problem):
    config_path.write_text(f"[tidy]\n{tidy_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


def test_an_unknown_key_is_refused(config_path):
    config_path.write_text("[tidy]\nevery = 5\n")

    with pytest.raises(ConfigError, match="unknown key tidy.every"):
        load_config(config_path)

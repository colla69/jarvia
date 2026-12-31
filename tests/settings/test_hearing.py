import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.hearing import HearingConfig


def test_reads_the_hearing_settings(config_path):
    config_path.write_text(
        '[hearing]\nmodel = "large-v3-turbo"\nlanguage = "auto"\nhints = ["Jarvia", "Ada"]\n'
    )

    hearing = load_config(config_path).section(HearingConfig)

    assert hearing == HearingConfig("large-v3-turbo", "auto", ("Jarvia", "Ada"))


def test_the_defaults_fit_an_owner_who_mostly_speaks_english(config_path):
    hearing = load_config(config_path).section(HearingConfig)

    assert hearing == HearingConfig("small", "en", ("Jarvia",))


def test_the_hints_can_be_empty(config_path):
    config_path.write_text("[hearing]\nhints = []\n")

    assert load_config(config_path).section(HearingConfig).hints == ()


@pytest.mark.parametrize(
    ("hearing_line", "problem"),
    [
        ('microphone = "x"', "unknown key hearing.microphone"),
        ('language = "klingon"', 'hearing.language must be one of "en", "de", "it", "auto"'),
        ('language = ["en"]', "hearing.language must be one of"),
        ("model = 3", "hearing.model must be a text"),
        ('model = "../small"', "hearing.model must be the name of a whisper model"),
        ('hints = "Jarvia"', "hearing.hints must be a list"),
        ('hints = [""]', "hearing.hints must be a list"),
    ],
)
def test_a_wrong_hearing_setting_is_named(config_path, hearing_line, problem):
    config_path.write_text(f"[hearing]\n{hearing_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

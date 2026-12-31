import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.attention import AttentionConfig


def test_reads_the_attention(config_path):
    config_path.write_text(
        '[brain]\nfolder = "/"\n[attention]\nnames = ["ada", "eda"]\nwindow_seconds = 7.5\n'
    )

    attention = load_config(config_path).section(AttentionConfig)

    assert attention.names == ("ada", "eda")
    assert attention.window_seconds == 7.5


@pytest.mark.parametrize("attention_section", ["", "[attention]\n"])
def test_the_attention_has_defaults(config_path, attention_section):
    config_path.write_text(f'[brain]\nfolder = "/"\n{attention_section}')

    attention = load_config(config_path).section(AttentionConfig)

    assert attention.names == ("jarvia", "jarvis", "java")
    assert attention.window_seconds == 20


def test_the_attention_window_can_be_zero(config_path):
    config_path.write_text('[brain]\nfolder = "/"\n[attention]\nwindow_seconds = 0\n')

    assert load_config(config_path).section(AttentionConfig).window_seconds == 0


@pytest.mark.parametrize(
    ("attention_line", "problem"),
    [
        ("nmaes = []", "unknown key attention.nmaes"),
        ('names = "jarvia"', "attention.names must be a list"),
        ("names = []", "attention.names must be a list"),
        ("names = [3]", "attention.names must be a list"),
        ('names = ["jarvia", " "]', "attention.names must be a list"),
        ('window_seconds = "20"', "attention.window_seconds must be a number"),
        ("window_seconds = true", "attention.window_seconds must be a number"),
        ("window_seconds = -1", "attention.window_seconds must be a number"),
        ("window_seconds = nan", "attention.window_seconds must be a number"),
    ],
)
def test_a_wrong_attention_setting_is_an_error_that_names_the_key(
    config_path, attention_line, problem
):
    config_path.write_text(f'[brain]\nfolder = "/"\n[attention]\n{attention_line}\n')

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


def test_an_attention_that_is_not_a_section_is_an_error_that_names_the_file(config_path):
    config_path.write_text('attention = "x"\n[brain]\nfolder = "/"\n')

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert "attention must be a section" in str(error_info.value)

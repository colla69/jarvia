import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.waiting import WaitingConfig


@pytest.mark.parametrize("waiting_section", ["", "[waiting]\n"])
def test_the_waiting_settings_have_defaults(config_path, waiting_section):
    config_path.write_text(waiting_section)

    waiting = load_config(config_path).section(WaitingConfig)

    assert waiting == WaitingConfig(update_every_seconds=120, ask_after_seconds=900)


def test_reads_changed_waiting_settings(config_path):
    config_path.write_text("[waiting]\nupdate_every_seconds = 0\nask_after_seconds = 60.5\n")

    waiting = load_config(config_path).section(WaitingConfig)

    assert waiting == WaitingConfig(update_every_seconds=0, ask_after_seconds=60.5)


@pytest.mark.parametrize(
    ("waiting_line", "problem"),
    [
        ("update_every_seconds = -1", "waiting.update_every_seconds must be a number of 0"),
        ("ask_after_seconds = -5", "waiting.ask_after_seconds must be a number of 0"),
        ('ask_after_seconds = "900"', "waiting.ask_after_seconds must be a number of 0"),
        ("update_every = 120", "unknown key waiting.update_every"),
    ],
)
def test_a_wrong_waiting_setting_is_an_error_that_names_the_key(
    config_path, waiting_line, problem
):
    config_path.write_text(f"[waiting]\n{waiting_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

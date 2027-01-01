import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.sessions import SessionsConfig


@pytest.mark.parametrize("sessions_section", ["", "[sessions]\n"])
def test_the_sessions_settings_have_defaults(config_path, sessions_section):
    config_path.write_text(sessions_section)

    sessions = load_config(config_path).section(SessionsConfig)

    assert sessions == SessionsConfig(local_every_seconds=5, helper_every_minutes=5)


@pytest.mark.parametrize(
    "sessions_lines",
    [
        "local_every_seconds = 0\nhelper_every_minutes = 0",
        "local_every_seconds = 2\nhelper_every_minutes = 1",
        "local_every_seconds = 300\nhelper_every_minutes = 120",
    ],
)
def test_reads_changed_sessions_settings(config_path, sessions_lines):
    config_path.write_text(f"[sessions]\n{sessions_lines}\n")

    load_config(config_path).section(SessionsConfig)


@pytest.mark.parametrize(
    ("sessions_line", "problem"),
    [
        ("local_every_seconds = 1", "sessions.local_every_seconds must be 0 or a number from 2"),
        ("local_every_seconds = 301", "sessions.local_every_seconds must be 0 or a number"),
        ("local_every_seconds = -1", "sessions.local_every_seconds must be 0 or a number"),
        ("local_every_seconds = true", "sessions.local_every_seconds must be 0 or a number"),
        ("local_every_seconds = nan", "sessions.local_every_seconds must be 0 or a number"),
        ("helper_every_minutes = 0.5", "sessions.helper_every_minutes must be 0 or a number"),
        ("helper_every_minutes = 121", "sessions.helper_every_minutes must be 0 or a number"),
        ('helper_every_minutes = "5"', "sessions.helper_every_minutes must be 0 or a number"),
        ("every_seconds = 5", "unknown key sessions.every_seconds"),
    ],
)
def test_sessions_settings_reject_values_out_of_range(config_path, sessions_line, problem):
    config_path.write_text(f"[sessions]\n{sessions_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

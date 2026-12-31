import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.update import UpdateConfig


@pytest.mark.parametrize("update_section", ["", "[update]\n"])
def test_the_update_follows_dev_by_default_and_by_itself(config_path, update_section):
    config_path.write_text(update_section)

    update = load_config(config_path).section(UpdateConfig)

    assert update == UpdateConfig(
        "https://github.com/colla69/jarvia.git", "dev", automatic=True, check_every_minutes=15
    )


def test_reads_the_update(config_path):
    config_path.write_text(
        '[update]\nrepository = "/made-up/jarvia"\nbranch = "main"\n'
        "automatic = false\ncheck_every_minutes = 5\n"
    )

    update = load_config(config_path).section(UpdateConfig)

    assert update == UpdateConfig("/made-up/jarvia", "main", automatic=False, check_every_minutes=5)


@pytest.mark.parametrize(
    ("update_line", "problem"),
    [
        ('version = "1"', "unknown key update.version"),
        ("repository = 3", "update.repository"),
        ('branch = " "', "update.branch"),
        ('automatic = "yes"', "update.automatic must be true or false"),
        ("check_every_minutes = 4", "update.check_every_minutes must be a number of 5 or more"),
        ("check_every_minutes = true", "update.check_every_minutes"),
    ],
)
def test_a_wrong_update_setting_is_an_error_that_names_the_key(config_path, update_line, problem):
    config_path.write_text(f"[update]\n{update_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

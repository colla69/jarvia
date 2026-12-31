import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.watch import WatchConfig


def test_reads_the_watch(config_path):
    config_path.write_text(
        '[watch]\nrepositories = ["ada/engine", "ada/loom.js"]\n'
        'labels = ["done"]\nevery_seconds = 30\n'
    )

    watch = load_config(config_path).section(WatchConfig)

    assert watch.repositories == ("ada/engine", "ada/loom.js")
    assert watch.labels == ("done",)
    assert watch.every_seconds == 30


@pytest.mark.parametrize("watch_section", ["", "[watch]\n", "[watch]\nrepositories = []\n"])
def test_the_watch_has_defaults(config_path, watch_section):
    config_path.write_text(watch_section)

    watch = load_config(config_path).section(WatchConfig)

    assert watch.repositories == ()
    assert watch.labels == ("on-dev", "needs-input")
    assert watch.every_seconds == 60


@pytest.mark.parametrize(
    ("watch_line", "problem"),
    [
        ("repos = []", "unknown key watch.repos"),
        ('repositories = "ada/engine"', "watch.repositories must be a list"),
        ("repositories = [3]", "watch.repositories must be a list"),
        ('repositories = ["engine"]', "watch.repositories must be a list"),
        ('repositories = ["https://github.com/ada/engine"]', "watch.repositories must be a list"),
        ("labels = []", "watch.labels must be a list"),
        ('labels = "on-dev"', "watch.labels must be a list"),
        ('labels = [" "]', "watch.labels must be a list"),
        ("every_seconds = 29", "watch.every_seconds must be a number of 30 or more"),
        ('every_seconds = "60"', "watch.every_seconds must be a number"),
        ("every_seconds = true", "watch.every_seconds must be a number"),
        ("every_seconds = nan", "watch.every_seconds must be a number"),
    ],
)
def test_a_wrong_watch_setting_is_an_error_that_names_the_key(config_path, watch_line, problem):
    config_path.write_text(f"[watch]\n{watch_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


def test_a_watch_that_is_not_a_section_is_an_error_that_names_the_file(config_path):
    config_path.write_text('watch = "x"\n[brain]\nfolder = "/"\n')

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert "watch must be a section" in str(error_info.value)

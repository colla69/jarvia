from pathlib import Path

import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.library import LibraryConfig


def test_reads_the_library_folder(config_path, made_up_home):
    config_path.write_text('[library]\nfolder = "~/Books"\n')

    library = load_config(config_path).section(LibraryConfig)

    assert library.folder == Path(made_up_home) / "Books"


@pytest.mark.parametrize("library_section", ["", "[library]\n", '[library]\nfolder = ""\n'])
def test_without_a_folder_the_library_is_off(config_path, library_section):
    config_path.write_text(library_section)

    assert load_config(config_path).section(LibraryConfig).folder is None


@pytest.mark.parametrize(
    ("library_line", "problem"),
    [
        ('place = "~/Books"', "unknown key library.place"),
        ("folder = 3", "library.folder must be a text"),
        ('folder = "Books"', 'library.folder must start with "/" or "~/"'),
    ],
)
def test_a_wrong_library_setting_is_named(config_path, library_line, problem):
    config_path.write_text(f"[library]\n{library_line}\n")

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)

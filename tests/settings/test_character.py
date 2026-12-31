import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.character import CharacterConfig


def test_reads_the_character(config_path):
    config_path.write_text(
        '[brain]\nfolder = "/"\n[character]\nname = "Ada"\naddress = "captain"\n'
    )

    character = load_config(config_path).section(CharacterConfig)

    assert character.name == "Ada"
    assert character.address == "captain"


@pytest.mark.parametrize("character_section", ["", "[character]\n"])
def test_the_character_has_defaults(config_path, character_section):
    config_path.write_text(f'[brain]\nfolder = "/"\n{character_section}')

    character = load_config(config_path).section(CharacterConfig)

    assert character.name == "Jarvia"
    assert character.address == "sir"


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ('character = "x"\n[brain]\nfolder = "/"\n', "character must be a section"),
        ('[brain]\nfolder = "/"\n[character]\nnmae = "x"\n', "unknown key character.nmae"),
        ('[brain]\nfolder = "/"\n[character]\nname = 3\n', "character.name must be a text"),
        ('[brain]\nfolder = "/"\n[character]\nname = ""\n', "character.name must not be empty"),
        ('[brain]\nfolder = "/"\n[character]\naddress = 3\n', "character.address must be a text"),
        (
            '[brain]\nfolder = "/"\n[character]\naddress = " "\n',
            "character.address must not be empty",
        ),
    ],
)
def test_a_wrong_character_is_an_error_that_names_the_file_and_the_problem(
    config_path, content, problem
):
    config_path.write_text(content)

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert problem in str(error_info.value)

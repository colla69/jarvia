import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.brain import BrainConfig


def test_reads_every_setting(config_path):
    config_path.write_text(
        '[brain]\ncommand = "other"\nextra_args = ["--model", "x"]\n'
        'model = "claude-made-up-4-5[1m]"\neffort = "xhigh"\n'
    )

    brain = load_config(config_path).section(BrainConfig)

    assert brain == BrainConfig(
        command="other",
        extra_args=("--model", "x"),
        model="claude-made-up-4-5[1m]",
        effort="xhigh",
    )


@pytest.mark.parametrize("content", ["", "[brain]\n"])
def test_the_brain_has_defaults(config_path, content):
    config_path.write_text(content)

    brain = load_config(config_path).section(BrainConfig)

    assert brain == BrainConfig(command="claude", extra_args=(), model="", effort="")


def test_the_old_folder_setting_is_an_error_that_names_the_variable(config_path):
    config_path.write_text('[brain]\nfolder = "/made-up/helper"\n')

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(error_info.value) == (
        f"{config_path}: brain.folder is no longer a setting. "
        "Set the environment variable JARVIA_HOME to move the helper folder."
    )


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("[brain]\ncomand = 3\n", "unknown key brain.comand"),
        ('brain = "/"\n', "brain must be a section"),
        ("[brain]\ncommand = 3\n", "brain.command must be a text"),
        ('[brain]\nextra_args = "-x"\n', "brain.extra_args must be a list of texts"),
        ("[brain]\nextra_args = [3]\n", "brain.extra_args must be a list of texts"),
        ('[brain]\nmodel = "--settings"\n', "brain.model may hold only"),
        ('[brain]\nmodel = "-x"\n', "brain.model may hold only"),
        ('[brain]\nmodel = "made up"\n', "brain.model may hold only"),
        ("[brain]\nmodel = 3\n", "brain.model must be a text"),
        ('[brain]\neffort = "huge"\n', "brain.effort must be empty or one of low"),
        ("[brain]\neffort = 3\n", "brain.effort must be empty or one of"),
    ],
)
def test_a_wrong_brain_is_an_error_that_names_the_file_and_the_problem(
    config_path, content, problem
):
    config_path.write_text(content)

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert problem in str(error_info.value)

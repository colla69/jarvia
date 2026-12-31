import pytest

from jarvia import __version__, commands
from jarvia.cli import main
from jarvia.discovery import IncompleteModule

MADE_UP_COMMAND = """
def register(subcommands):
    subcommands.add_parser("made_up", help="a made-up command")


def run(arguments, dependencies):
    print("The made-up command ran.")
    return 7
"""


def test_version_flag_prints_the_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"jarvia {__version__}"


def test_no_arguments_prints_help_and_succeeds(capsys):
    assert main([]) == 0
    assert "usage: jarvia" in capsys.readouterr().out


def test_a_command_module_is_found_without_being_listed_anywhere(add_module, capsys):
    add_module(commands, "made_up", MADE_UP_COMMAND)

    assert main(["made_up"]) == 7

    assert capsys.readouterr().out == "The made-up command ran.\n"


def test_a_module_that_starts_with_an_underscore_is_not_a_command(add_module, capsys):
    add_module(commands, "_made_up", MADE_UP_COMMAND)

    with pytest.raises(SystemExit) as exit_info:
        main(["made_up"])

    assert exit_info.value.code == 2
    assert "invalid choice: 'made_up'" in capsys.readouterr().err


def test_a_command_module_without_register_fails_at_start_and_is_named(add_module):
    add_module(commands, "made_up", "def run(arguments, dependencies):\n    return 0\n")

    with pytest.raises(IncompleteModule, match=r"^jarvia\.commands\.made_up must define register$"):
        main([])

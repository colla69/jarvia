import pytest

import jarvia.commands
import jarvia.settings
from jarvia.cli import main
from jarvia.commands import selfcheck


@pytest.fixture(autouse=True)
def qt():
    """The self-check imports every module, also those with Qt."""
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)


def test_a_complete_jarvia_passes(capsys):
    assert main(["selfcheck"]) == 0

    assert capsys.readouterr() == ("This Jarvia is complete.\n", "")


def test_a_module_that_cannot_be_imported_is_one_line(add_module, capsys):
    # The underscore: it is no command, so only the self-check looks at it.
    add_module(jarvia.commands, "_broken", "raise RuntimeError('made-up\\nproblem')\n")

    assert main(["selfcheck"]) == 1

    assert capsys.readouterr() == ("", "RuntimeError: made-up problem\n")


def test_a_command_that_does_not_register_fails(add_module, capsys):
    add_module(
        jarvia.commands,
        "silent",
        "def register(subcommands): pass\ndef run(arguments, dependencies): pass\n",
    )

    assert main(["selfcheck"]) == 1

    assert "jarvia.commands.silent does not register its command" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["plugin_folder", "LAUNCHER_TEMPLATE_NAME", "CONFIG_NAME"])
def test_a_missing_file_fails(monkeypatch, tmp_path, capsys, name):
    if name == "plugin_folder":
        monkeypatch.setattr(selfcheck, name, lambda: tmp_path)
    elif name == "CONFIG_NAME":
        monkeypatch.setattr(selfcheck, "_TEMPLATE_NAMES", ("missing.toml",))
    else:
        monkeypatch.setattr(selfcheck, name, "missing.sh")

    assert main(["selfcheck"]) == 1

    assert "FileNotFoundError" in capsys.readouterr().err

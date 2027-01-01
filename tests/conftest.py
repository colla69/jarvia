import os
import sys
from pathlib import Path

import pytest

# Qt draws nothing on a screen in a test. This must be set before Qt is imported.
os.environ["QT_QPA_PLATFORM"] = "offscreen"

FAKE_CLAUDE_SCRIPT = Path(__file__).parent / "fixtures" / "fake_claude.py"


@pytest.fixture(autouse=True)
def made_up_home(tmp_path_factory, monkeypatch):
    """No test may read or write the real home folder, also when it forgets to set one."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("JARVIA_HOME", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    return home


@pytest.fixture(autouse=True)
def sound_system_without_devices(monkeypatch):
    """No test may ask the real sound system of this machine for its devices."""
    from jarvia.voice import named_device

    monkeypatch.setattr(named_device, "system_inputs_named", lambda wanted: [])
    monkeypatch.setattr(named_device, "system_outputs_named", lambda wanted: [])


@pytest.fixture(scope="session")
def fake_claude(tmp_path_factory):
    """A command that runs the fake with the Python of this test run, on any system."""
    command = tmp_path_factory.mktemp("bin") / "claude"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLAUDE_SCRIPT}" "$@"\n')
    command.chmod(0o755)
    return str(command)


@pytest.fixture
def add_module(tmp_path_factory, monkeypatch):
    """A function that adds a made-up module to a package until the test ends."""
    added_modules = []

    def add(package, name, source):
        folder = tmp_path_factory.mktemp("made-up-modules")
        (folder / f"{name}.py").write_text(source)
        monkeypatch.setattr(package, "__path__", [*package.__path__, str(folder)])
        added_modules.append((package, name))

    yield add
    for package, name in added_modules:
        sys.modules.pop(f"{package.__name__}.{name}", None)
        vars(package).pop(name, None)

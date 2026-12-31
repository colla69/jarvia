import sys
import types

import pytest

from fakes import FakeListener, FakeSpeaker


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """The default config file of this test. It names a folder that exists."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "jarvia" / "config.toml"
    path.parent.mkdir()
    path.write_text(f'[brain]\nfolder = "{tmp_path}"\n')
    return path


class FakeDeskWindow(FakeListener, FakeSpeaker):
    """The window of `jarvia run`, without Qt."""

    def __init__(self, utterances):
        FakeListener.__init__(self, utterances)
        FakeSpeaker.__init__(self)
        self.brain_failures = 0

    def report_brain_failure(self):
        self.brain_failures += 1


class FakeDesk:
    """Stands in for the Qt part of `jarvia run`. Each window hears `utterances`."""

    def __init__(self):
        self.utterances = []
        self.windows = []
        self.errors = []
        self.names_and_folders = []
        self.another_jarvia_runs = False
        self.show_requests = 0

    def show_running_jarvia(self):
        self.show_requests += 1
        return self.another_jarvia_runs

    def run_desk(self, name, helper_folder, converse):
        self.names_and_folders.append((name, helper_folder))
        window = FakeDeskWindow(self.utterances)
        self.windows.append(window)
        converse(window)
        return 0

    def show_start_error(self, message):
        self.errors.append(message)


@pytest.fixture
def desk(monkeypatch):
    """A fake in the place of the module with the Qt parts, so these tests run without Qt."""
    fake = FakeDesk()
    fake_module = types.ModuleType("jarvia.desk.app")
    fake_module.run_desk = fake.run_desk
    fake_module.show_start_error = fake.show_start_error
    fake_module.show_running_jarvia = fake.show_running_jarvia
    monkeypatch.setitem(sys.modules, "jarvia.desk.app", fake_module)
    return fake

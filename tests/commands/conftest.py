import sys
import types

import pytest

from fakes import FakeListener, FakeRouter, FakeSpeaker


@pytest.fixture(autouse=True)
def router(monkeypatch):
    """The router of the connection, in place of the one that starts `claude`."""
    fake = FakeRouter()
    monkeypatch.setattr("jarvia.commands._conversation.create_claude_router", lambda config: fake)
    return fake


class FakeSessionListRefresh:
    """Records how the conversation set up the refresh, and never asks the brain."""

    def __init__(self, brain, every_seconds, is_wanted, *, after_opening):
        self.every_seconds = every_seconds
        self.is_wanted = is_wanted
        self.after_opening = after_opening
        self.is_running = False

    def start(self):
        self.is_running = True

    def stop(self):
        self.is_running = False


@pytest.fixture(autouse=True)
def session_list_refreshes(monkeypatch):
    """No test may run the real `claude agents`, nor ask a fake brain for the session list.

    Holds each refresh that a conversation made.
    """
    monkeypatch.setattr(
        "jarvia.commands._conversation.read_local_sessions", lambda *args, **kwargs: None
    )
    made = []

    def make(*args, **kwargs):
        refresh = FakeSessionListRefresh(*args, **kwargs)
        made.append(refresh)
        return refresh

    monkeypatch.setattr("jarvia.commands._conversation.SessionListRefresh", make)
    return made


class FakeThreadTidying:
    """Records how the conversation set up the tidy pass, and never starts `claude`."""

    def __init__(self, folder, ask_model, every_seconds):
        self.folder = folder
        self.every_seconds = every_seconds
        self.is_running = False
        self.was_started = False

    def start(self):
        self.is_running = True
        self.was_started = True

    def stop(self):
        self.is_running = False


@pytest.fixture(autouse=True)
def thread_tidyings(monkeypatch):
    """No test may start the real `claude` for the tidy pass. Holds each pass that was made."""
    made = []

    def make(*args, **kwargs):
        tidying = FakeThreadTidying(*args, **kwargs)
        made.append(tidying)
        return tidying

    monkeypatch.setattr("jarvia.commands._conversation.ThreadTidying", make)
    return made


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """The config file in the helper folder of this test, which is `tmp_path`."""
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    path = tmp_path / "config.toml"
    path.write_text("[brain]\n")
    return path


@pytest.fixture
def old_config_path(made_up_home):
    """A settings file where an older Jarvia read it."""
    path = made_up_home / ".config" / "jarvia" / "config.toml"
    path.parent.mkdir(parents=True)
    path.write_text('[character]\naddress = "captain"\n')
    return path


class FakeDeskWindow(FakeListener, FakeSpeaker):
    """The window of `jarvia run`, without Qt."""

    def __init__(self, utterances):
        FakeListener.__init__(self, utterances)
        FakeSpeaker.__init__(self)
        self.brain_failures = 0
        self.notes = []
        self.answering_models = []
        self.is_visible = False

    def isVisible(self):
        return self.is_visible

    def report_brain_failure(self):
        self.brain_failures += 1

    def report_note(self, text):
        self.notes.append(text)

    def report_answering_model(self, model_name):
        self.answering_models.append(model_name)


class FakeDesk:
    """Stands in for the Qt part of `jarvia run`. Each window hears `utterances`."""

    def __init__(self):
        self.utterances = []
        self.windows = []
        self.errors = []
        self.names_and_folders = []
        self.start_notes = []
        self.another_jarvia_runs = False
        self.show_requests = 0
        # The window connects to this session, as a click on its card would.
        self.connected_before_the_conversation = None

    def show_running_jarvia(self):
        self.show_requests += 1
        return self.another_jarvia_runs

    def run_desk(
        self,
        name,
        helper_folder,
        converse,
        *,
        start_note,
        on_ready,
        waiting_lines,
        session_cards,
        thread_list,
        thread_lines,
        delete_thread,
        renamed_thread,
        delete_session,
        connection,
        screenshots_folder,
        session_text,
        brain_settings,
        session_models,
    ):
        self.names_and_folders.append((name, helper_folder))
        self.brain_settings = brain_settings
        self.session_models = session_models
        self.screenshots_folder = screenshots_folder
        self.session_text = session_text
        self.connection = connection
        if self.connected_before_the_conversation is not None:
            connection.connect(self.connected_before_the_conversation)
        self.waiting_lines = waiting_lines
        self.session_cards = session_cards
        self.thread_list = thread_list
        self.thread_lines = thread_lines
        self.delete_thread = delete_thread
        self.renamed_thread = renamed_thread
        self.delete_session = delete_session
        self.start_notes.append(start_note)
        window = FakeDeskWindow(self.utterances)
        self.windows.append(window)
        on_ready()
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

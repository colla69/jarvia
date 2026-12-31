import io
import json
import os
import signal
import sys
import threading
import types

import pytest

from fakes import FakeBrain, FakeListener, FakeNoticeSource, FakeSpeaker
from jarvia import __version__
from jarvia.abilities import plugin_folder
from jarvia.autostart import AutostartError, AutostartStatus
from jarvia.character import character_prompt
from jarvia.cli import main
from jarvia.config import EXAMPLE_CONFIG
from jarvia.guard import settings_with_guard
from jarvia.notices import NoticeInbox

SURVEY_REQUEST = "This is the first start on this machine. Run the survey."


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """The default config file of this test. It names a folder that exists."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "jarvia" / "config.toml"
    path.parent.mkdir()
    path.write_text(f'[brain]\nfolder = "{tmp_path}"\n')
    return path


def test_version_flag_prints_the_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"jarvia {__version__}"


def test_no_arguments_prints_help_and_succeeds(capsys):
    assert main([]) == 0
    assert "usage: jarvia" in capsys.readouterr().out


def test_chat_prints_the_answers_in_order_and_closes_the_brain(
    config_path, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\nThanks\n"))
    brain = FakeBrain([["It is done. Tests", " pass."], ["You are welcome."]])
    received_folders = []

    def create_brain(config):
        received_folders.append(config.brain.folder)
        return brain

    assert main(["chat"], create_brain) == 0

    assert capsys.readouterr().out == "It is done.\nTests pass.\nYou are welcome.\n"
    assert brain.questions == ["How is the build?", "Thanks"]
    assert brain.is_closed
    assert received_folders == [tmp_path]


def test_chat_records_what_the_owner_says_for_the_guard(config_path, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("remove it\nyes\n"))

    assert main(["chat"], lambda config: FakeBrain([["Shall I?"], ["Done."]])) == 0

    last_utterance = json.loads((tmp_path / ".jarvia" / "last-utterance.json").read_text())
    assert last_utterance["text"] == "yes"


def test_chat_goes_on_when_it_cannot_record_what_the_owner_says(
    config_path, tmp_path, monkeypatch, capsys, caplog
):
    (tmp_path / ".jarvia").write_text("a file in the place of the folder")
    monkeypatch.setattr("sys.stdin", io.StringIO("a private sentence\n"))

    assert main(["chat"], lambda config: FakeBrain([["Done."]])) == 0

    assert capsys.readouterr().out == "Done.\n"
    assert [record.message for record in caplog.records] == ["utterance_not_recorded"]
    assert "a private sentence" not in caplog.text


class TerminalStream(io.StringIO):
    def isatty(self) -> bool:
        return True


class FakeChatScreen:
    created_with_names: list[str] = []

    def __init__(self, name: str) -> None:
        FakeChatScreen.created_with_names.append(name)
        self.said: list[str] = []

    def next_utterance(self) -> str | None:
        return None

    def say(self, text: str) -> None:
        self.said.append(text)


@pytest.mark.parametrize(
    ("stdin_is_a_terminal", "stdout_is_a_terminal", "uses_the_screen"),
    [(True, True, True), (True, False, False), (False, True, False), (False, False, False)],
)
def test_chat_uses_the_chat_screen_only_in_a_terminal(
    config_path, monkeypatch, stdin_is_a_terminal, stdout_is_a_terminal, uses_the_screen
):
    config_path.write_text(config_path.read_text() + '[character]\nname = "Friday"\n')
    monkeypatch.setattr("sys.stdin", TerminalStream() if stdin_is_a_terminal else io.StringIO())
    monkeypatch.setattr("sys.stdout", TerminalStream() if stdout_is_a_terminal else io.StringIO())
    monkeypatch.setattr("jarvia.cli.ChatScreen", FakeChatScreen)
    monkeypatch.setattr(FakeChatScreen, "created_with_names", [])

    assert main(["chat"], lambda config: FakeBrain([])) == 0

    assert FakeChatScreen.created_with_names == (["Friday"] if uses_the_screen else [])


def test_chat_passes_the_settings_to_the_claude_command(
    config_path, tmp_path, fake_claude, monkeypatch, capsys
):
    report_path = tmp_path / "report.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_REPORT", str(report_path))
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\n"))
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\ncommand = "{fake_claude}"\nextra_args = ["--made-up"]\n'
    )

    assert main(["chat"]) == 0

    assert capsys.readouterr().out == "It is done.\n"
    start = json.loads(report_path.read_text().splitlines()[0])
    assert start["folder"] == str(tmp_path.resolve())
    guard_arguments = ["--settings", settings_with_guard(tmp_path)]
    plugin_arguments = ["--plugin-dir", str(plugin_folder())]
    assert start["arguments"][-5:] == [*guard_arguments, *plugin_arguments, "--made-up"]


def test_chat_hands_the_character_to_the_brain_factory(config_path, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\n[character]\nname = "Ada"\naddress = "captain"\n'
    )
    received_characters = []

    def create_brain(config):
        received_characters.append((config.character.name, config.character.address))
        return FakeBrain([])

    assert main(["chat"], create_brain) == 0
    assert received_characters == [("Ada", "captain")]


def test_chat_gives_the_character_to_the_claude_command(
    config_path, tmp_path, fake_claude, monkeypatch
):
    report_path = tmp_path / "report.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_REPORT", str(report_path))
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\n"))
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\ncommand = "{fake_claude}"\n'
        '[character]\nname = "Ada"\naddress = "captain"\n'
    )

    assert main(["chat"]) == 0

    start = json.loads(report_path.read_text().splitlines()[0])
    assert character_prompt("Ada", "captain") in start["arguments"]


def test_chat_acknowledges_a_slow_answer_with_the_address_of_the_owner(
    config_path, tmp_path, monkeypatch
):
    something_was_printed = threading.Event()

    class WatchedOutput(io.StringIO):
        def write(self, text):
            something_was_printed.set()
            return super().write(text)

    class WaitingBrain(FakeBrain):
        def ask(self, text):
            assert something_was_printed.wait(5)
            yield from super().ask(text)

    output = WatchedOutput()
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\n"))
    monkeypatch.setattr("sys.stdout", output)
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\n[character]\naddress = "captain"\n'
        "[conversation]\nacknowledge_after_seconds = 0.02\n"
    )

    assert main(["chat"], lambda config: WaitingBrain([["It is done."]])) == 0

    assert output.getvalue() == "One moment, captain.\nIt is done.\n"


def test_chat_reads_the_config_file_named_on_the_command_line(config_path, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    other_path = tmp_path / "other.toml"
    other_path.write_text(f'[brain]\nfolder = "{tmp_path}"\ncommand = "other"\n')
    received_commands = []

    def create_brain(config):
        received_commands.append(config.brain.command)
        return FakeBrain([])

    assert main(["chat", "--config", str(other_path)], create_brain) == 0
    assert received_commands == ["other"]


def test_chat_closes_the_brain_and_succeeds_after_ctrl_c(config_path, monkeypatch):
    class InterruptedStream(io.StringIO):
        def readline(self, *args):
            raise KeyboardInterrupt

    monkeypatch.setattr("sys.stdin", InterruptedStream())
    brain = FakeBrain([])

    assert main(["chat"], lambda config: brain) == 0
    assert brain.is_closed


class NoticingBrain(FakeBrain, FakeNoticeSource):
    """A brain that also has notices."""

    def __init__(self, notices):
        FakeBrain.__init__(self, [])
        FakeNoticeSource.__init__(self, notices)


def end_the_chat_after_these_lines(monkeypatch, expected_lines, ending="end of input"):
    """Keep the input open until the chat has printed all these lines, in any order."""
    everything_was_printed = threading.Event()

    class WatchedOutput(io.StringIO):
        def write(self, text):
            written_length = super().write(text)
            if set(expected_lines) <= set(self.getvalue().splitlines()):
                everything_was_printed.set()
            return written_length

    class InputThatWaitsForTheLines(io.StringIO):
        def readline(self, *args):
            assert everything_was_printed.wait(5)
            if ending == "Ctrl+C":
                raise KeyboardInterrupt
            return ""

    monkeypatch.setattr("sys.stdin", InputThatWaitsForTheLines())
    monkeypatch.setattr("sys.stdout", WatchedOutput())


@pytest.mark.parametrize("ending", ["end of input", "Ctrl+C"])
def test_chat_speaks_notices_until_it_ends(config_path, monkeypatch, ending):
    end_the_chat_after_these_lines(monkeypatch, ["The build is done."], ending)
    brain = NoticingBrain(["The build is done."])

    assert main(["chat"], lambda config: brain) == 0

    assert brain.is_closed
    assert "announcer" not in [thread.name for thread in threading.enumerate()]


class FakeGitHubWatch(FakeNoticeSource):
    created: list["FakeGitHubWatch"] = []

    def __init__(self, repositories, labels, every_seconds):
        super().__init__(["engine: issue 1, Add gears, needs you."])
        self.settings = (repositories, labels, every_seconds)
        self.events = []
        FakeGitHubWatch.created.append(self)

    def start(self):
        self.events.append("start")

    def stop(self):
        self.events.append("stop")


@pytest.fixture
def created_watches(monkeypatch):
    created = []
    monkeypatch.setattr("jarvia.cli.GitHubWatch", FakeGitHubWatch)
    monkeypatch.setattr(FakeGitHubWatch, "created", created)
    return created


def test_chat_speaks_the_notices_of_all_sources_and_logs_them(
    config_path, tmp_path, monkeypatch, created_watches
):
    config_path.write_text(
        f'[brain]\nfolder = "{tmp_path}"\n'
        '[watch]\nrepositories = ["ada/engine"]\nlabels = ["done"]\nevery_seconds = 45\n'
    )
    assert main(["notify", "hello"]) == 0
    notices = ["hello", "The build is done.", "engine: issue 1, Add gears, needs you."]
    end_the_chat_after_these_lines(monkeypatch, notices)

    assert main(["chat"], lambda config: NoticingBrain(["The build is done."])) == 0

    [watch] = created_watches
    assert watch.settings == (("ada/engine",), ("done",), 45)
    assert watch.events == ["start", "stop"]
    logged_lines = (tmp_path / "notices.log").read_text().splitlines()
    assert sorted(line.split(" ", 2)[2] for line in logged_lines) == sorted(notices)


def test_chat_without_repositories_does_not_watch_github(config_path, monkeypatch, created_watches):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    assert main(["chat"], lambda config: FakeBrain([])) == 0

    assert created_watches == []


@pytest.mark.parametrize("arguments", [["The backup is done."], ["The", "backup", "is", "done."]])
def test_notify_puts_the_text_into_the_inbox(config_path, tmp_path, capsys, arguments):
    assert main(["notify", *arguments]) == 0

    assert capsys.readouterr() == ("", "")
    assert NoticeInbox(tmp_path / "notices").next_notice(0) == "The backup is done."


def test_notify_uses_the_config_file_named_on_the_command_line(config_path, tmp_path):
    helper = tmp_path / "other-helper"
    helper.mkdir()
    other_path = tmp_path / "other.toml"
    other_path.write_text(f'[brain]\nfolder = "{helper}"\n')

    assert main(["notify", "hello", "--config", str(other_path)]) == 0

    assert NoticeInbox(helper / "notices").next_notice(0) == "hello"


@pytest.mark.parametrize("config_text", ['[brain]\nfolder = "/made-up/helper"\n', "[brain\n"])
def test_notify_without_a_helper_folder_fails_with_one_line(config_path, capsys, config_text):
    config_path.write_text(config_text)

    assert main(["notify", "hello"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1


def test_chat_without_a_config_starts_the_brain_in_a_new_helper_folder(
    config_path, tmp_path, monkeypatch, capsys
):
    config_path.unlink()
    folder = tmp_path / "made-up-helper"
    monkeypatch.setattr("jarvia.config.DEFAULT_HELPER_FOLDER", str(folder))
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    received_folders = []
    brain = FakeBrain([["A new machine."]])

    def create_brain(config):
        assert (config.brain.folder / "CLAUDE.md").is_file()
        received_folders.append(config.brain.folder)
        return brain

    assert main(["chat"], create_brain) == 0

    output = capsys.readouterr()
    assert output.out == "A new machine.\n"
    assert output.err == f"Created the helper folder {folder}.\n"
    assert received_folders == [folder]
    assert brain.questions == [SURVEY_REQUEST]


@pytest.mark.parametrize(
    ("notes", "expected_questions"),
    [
        ("Not surveyed yet.\n", [SURVEY_REQUEST, "Hello"]),
        ("- System: made up\n", ["Hello"]),
    ],
)
def test_chat_opens_with_the_survey_only_when_the_helper_needs_it(
    config_path, tmp_path, monkeypatch, notes, expected_questions
):
    (tmp_path / "CLAUDE.md").write_text(f"## This machine\n\n{notes}")
    monkeypatch.setattr("sys.stdin", io.StringIO("Hello\n"))
    brain = FakeBrain([["One."], ["Two."]])

    assert main(["chat"], lambda config: brain) == 0

    assert brain.questions == expected_questions


def test_chat_says_nothing_about_a_helper_folder_that_exists(config_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    assert main(["chat"], lambda config: FakeBrain([])) == 0

    assert capsys.readouterr().err == ""


def test_chat_stops_when_it_cannot_create_the_helper_folder(
    config_path, tmp_path, monkeypatch, capsys
):
    folder = tmp_path / "made-up-helper"
    config_path.write_text(f'[brain]\nfolder = "{folder}"\n')
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    def create_brain(config):
        pytest.fail("the brain was created without its folder")

    assert main(["chat"], create_brain) == 2

    output = capsys.readouterr()
    assert output.out == ""
    assert str(folder) in output.err


def test_chat_with_a_wrong_config_shows_an_example(config_path, capsys):
    config_path.write_text("[brain\n")

    def create_brain(config):
        pytest.fail("the brain was created with a wrong config")

    assert main(["chat"], create_brain) == 2

    output = capsys.readouterr()
    assert output.out == ""
    problem, hint, example = output.err.split("\n", 2)
    assert "not valid TOML" in problem
    assert str(config_path) in hint
    assert example == EXAMPLE_CONFIG


@pytest.fixture
def session_config(config_path, tmp_path, fake_claude, monkeypatch):
    """A helper folder with one made-up project, and a fake `claude` that stays alive."""
    helper = tmp_path / "helper"
    (tmp_path / "work" / "makeMyTaxes").mkdir(parents=True)
    helper.mkdir()
    (helper / "projects.txt").write_text(f"{tmp_path / 'work'}\n")
    config_path.write_text(f'[brain]\nfolder = "{helper}"\ncommand = "{fake_claude}"\n')
    monkeypatch.setenv("FAKE_CLAUDE_IGNORES_CLOSED_STDIN", "1")
    monkeypatch.setattr("jarvia.sessions.STARTUP_WAIT_SECONDS", 0.1)
    yield helper
    for pid_file in (helper / "sessions").glob("*.pid"):
        pid = int(pid_file.read_text())
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)


def test_session_open_prints_the_line_to_say(session_config, capsys):
    assert main(["session", "open", "make", "my", "taxes"]) == 0

    assert capsys.readouterr().out == "Opened a session in makeMyTaxes.\n"
    assert (session_config / "sessions" / "makeMyTaxes.pid").exists()


def test_session_open_fails_when_the_session_ends_at_once(
    session_config, config_path, tmp_path, monkeypatch, capsys
):
    command = tmp_path / "ending-claude"
    command.write_text("#!/bin/sh\necho 'Made-up trust problem' >&2\nexit 1\n")
    command.chmod(0o755)
    config_path.write_text(f'[brain]\nfolder = "{session_config}"\ncommand = "{command}"\n')
    monkeypatch.setattr("jarvia.sessions.STARTUP_WAIT_SECONDS", 5)

    assert main(["session", "open", "makeMyTaxes"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "The session in makeMyTaxes ended at once: Made-up trust problem\n"
    assert not (session_config / "sessions" / "makeMyTaxes.pid").exists()


def test_session_open_of_a_running_session_says_so_and_succeeds(session_config, capsys):
    main(["session", "open", "makeMyTaxes"])
    capsys.readouterr()

    assert main(["session", "open", "makeMyTaxes"]) == 0

    assert capsys.readouterr().out == "A session in makeMyTaxes is already running.\n"


def test_session_list_names_the_running_sessions(session_config, capsys):
    assert main(["session", "list"]) == 0
    assert capsys.readouterr().out == "No session that I started is running.\n"

    main(["session", "open", "makeMyTaxes"])
    capsys.readouterr()

    assert main(["session", "list"]) == 0
    assert capsys.readouterr().out == "Running sessions that I started: makeMyTaxes.\n"


def test_session_stop_prints_the_line_to_say(session_config, capsys):
    main(["session", "open", "makeMyTaxes"])
    pid = int((session_config / "sessions" / "makeMyTaxes.pid").read_text())
    capsys.readouterr()

    assert main(["session", "stop", "makeMyTaxes"]) == 0

    assert capsys.readouterr().out == "Stopped the session in makeMyTaxes.\n"
    os.waitpid(pid, 0)


@pytest.mark.parametrize(
    "arguments",
    [["session", "open", "unknown"], ["session", "stop", "makeMyTaxes"]],
)
def test_a_session_error_prints_one_line_to_stderr_and_fails(session_config, arguments, capsys):
    assert main(arguments) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1


def test_session_open_without_project_folders_says_where_to_add_them(session_config, capsys):
    (session_config / "projects.txt").unlink()

    assert main(["session", "open", "makeMyTaxes"]) == 1

    assert capsys.readouterr().err == (
        "I do not know your project folders yet. Add them to projects.txt in the helper folder.\n"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        ["session", "open", "makeMyTaxes", "--config", "other.toml"],
        ["session", "stop", "makeMyTaxes", "--config", "other.toml"],
        ["session", "list", "--config", "other.toml"],
    ],
)
def test_session_actions_refuse_another_config(session_config, arguments):
    with pytest.raises(SystemExit) as refusal:
        main(arguments)

    assert refusal.value.code == 2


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


def test_chat_and_run_hold_the_same_conversation(config_path, tmp_path, monkeypatch, desk):
    config_path.write_text(
        config_path.read_text() + '[character]\nname = "Friday"\naddress = "boss"\n'
    )
    conversations = []

    def recording_run_conversation(listener, brain, speaker, **settings):
        settings["record_utterance"] = settings["record_utterance"] is not None
        settings["speaking"] = settings["speaking"] is not None
        conversations.append(settings)

    monkeypatch.setattr("jarvia.cli.run_conversation", recording_run_conversation)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    assert main(["chat"], lambda config: FakeBrain([])) == 0
    assert main(["run"], lambda config: FakeBrain([])) == 0

    chat_conversation, run_conversation = conversations
    assert run_conversation == chat_conversation
    assert run_conversation["acknowledgement"] == "One moment, boss."
    assert desk.names_and_folders == [("Friday", tmp_path)]


def test_run_answers_in_the_window_and_closes_the_brain(config_path, tmp_path, desk):
    desk.utterances = ["How is the build?"]
    brain = FakeBrain([["It is done. Tests", " pass."]])

    assert main(["run"], lambda config: brain) == 0

    assert desk.windows[0].spoken == ["It is done.", "Tests pass."]
    assert brain.questions == ["How is the build?"]
    assert brain.is_closed
    last_utterance = json.loads((tmp_path / ".jarvia" / "last-utterance.json").read_text())
    assert last_utterance["text"] == "How is the build?"


def test_run_reports_a_failing_brain_to_the_window(config_path, desk):
    desk.utterances = ["How is the build?"]

    assert main(["run"], lambda config: FakeBrain([[RuntimeError("the brain died")]])) == 0

    window = desk.windows[0]
    assert window.brain_failures == 1
    assert window.spoken == ["Something went wrong. I could not get an answer."]


def test_run_with_a_wrong_config_shows_the_error_and_fails(config_path, desk):
    config_path.write_text("[brain\n")

    def create_brain(config):
        pytest.fail("the brain was created with a wrong config")

    assert main(["run"], create_brain) == 2

    [error] = desk.errors
    assert "not valid TOML" in error
    assert desk.windows == []


def test_a_second_run_shows_the_first_window_and_succeeds(config_path, desk, capsys):
    desk.another_jarvia_runs = True

    def create_brain(config):
        pytest.fail("a second Jarvia started a brain")

    assert main(["run"], create_brain) == 0

    assert capsys.readouterr().out == "Jarvia is already running.\n"
    assert desk.show_requests == 1
    assert desk.windows == []


def test_run_starts_when_no_other_jarvia_runs(config_path, desk, capsys):
    assert main(["run"], lambda config: FakeBrain([])) == 0

    assert "already running" not in capsys.readouterr().out
    assert len(desk.windows) == 1


def test_show_brings_the_running_window_to_the_front(desk, capsys):
    desk.another_jarvia_runs = True

    assert main(["show"]) == 0

    assert desk.show_requests == 1
    assert capsys.readouterr() == ("", "")


def test_show_without_a_running_jarvia_says_how_to_start_it_and_fails(desk, capsys):
    assert main(["show"]) == 1

    assert capsys.readouterr() == ("", "Jarvia is not running. Start it with: jarvia run\n")


@pytest.mark.parametrize("another_jarvia_runs", [True, False])
def test_notify_and_session_do_not_depend_on_a_running_jarvia(
    config_path, tmp_path, desk, capsys, another_jarvia_runs
):
    desk.another_jarvia_runs = another_jarvia_runs

    assert main(["notify", "The backup is done."]) == 0
    assert main(["session", "list"]) == 0

    assert capsys.readouterr().out == "No session that I started is running.\n"
    assert NoticeInbox(tmp_path / "notices").next_notice(0) == "The backup is done."
    assert desk.show_requests == 0


class FakeAutostart:
    def __init__(self, status=None, error=None):
        self.actions = []
        self._status = status
        self._error = error

    def _record(self, action):
        self.actions.append(action)
        if self._error is not None:
            raise self._error

    def install(self):
        self._record("install")

    def uninstall(self):
        self._record("uninstall")

    def status(self):
        self._record("status")
        return self._status


@pytest.mark.parametrize(
    ("action", "line"),
    [
        ("install", "Jarvia now starts when you log in."),
        ("uninstall", "Jarvia no longer starts by itself."),
    ],
)
def test_service_switches_the_start_at_login(monkeypatch, capsys, action, line):
    autostart = FakeAutostart()
    monkeypatch.setattr("jarvia.cli.system_autostart", lambda: autostart)

    assert main(["service", action]) == 0

    assert autostart.actions == [action]
    assert capsys.readouterr() == (f"{line}\n", "")


@pytest.mark.parametrize(
    ("is_installed", "is_running", "line"),
    [
        (True, True, "Jarvia starts when you log in, and the service is running."),
        (True, False, "Jarvia starts when you log in, but the service is not running."),
        (False, True, "Jarvia does not start when you log in, but the service is running."),
        (False, False, "Jarvia does not start when you log in, and the service is not running."),
    ],
)
def test_service_status_is_one_sentence(monkeypatch, capsys, is_installed, is_running, line):
    autostart = FakeAutostart(AutostartStatus(is_installed, is_running))
    monkeypatch.setattr("jarvia.cli.system_autostart", lambda: autostart)

    assert main(["service", "status"]) == 0

    assert capsys.readouterr() == (f"{line}\n", "")


@pytest.mark.parametrize("action", ["install", "uninstall", "status"])
@pytest.mark.parametrize("error", [AutostartError("Made-up problem"), OSError("Made-up problem")])
def test_a_service_error_prints_one_line_to_stderr_and_fails(monkeypatch, capsys, action, error):
    monkeypatch.setattr("jarvia.cli.system_autostart", lambda: FakeAutostart(error=error))

    assert main(["service", action]) == 1

    assert capsys.readouterr() == ("", "Made-up problem\n")


def test_service_on_another_system_says_so_and_fails(monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")

    assert main(["service", "install"]) == 1

    assert capsys.readouterr() == (
        "",
        "Starting at login is not supported on this system yet.\n",
    )

import io
import json
import threading

import pytest

from fakes import FakeBrain, FakeNoticeSource
from jarvia.abilities import plugin_folder
from jarvia.character import character_prompt
from jarvia.cli import main
from jarvia.guard import settings_with_guard
from jarvia.phrases import ACKNOWLEDGEMENTS
from jarvia.session_board import BOARD_FOLDER_NAME, CardState, cards, set_card
from jarvia.settings._example import example_config
from jarvia.settings.brain import BrainConfig
from jarvia.settings.character import CharacterConfig
from jarvia.threads import lines_of

SURVEY_REQUEST = "This is the first start on this machine. Run the survey."


def test_chat_prints_the_answers_in_order_and_closes_the_brain(config_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\nThanks\n"))
    brain = FakeBrain([["It is done. Tests", " pass."], ["You are welcome."]])

    assert main(["chat"], lambda config: brain) == 0

    assert capsys.readouterr().out == "It is done.\nTests pass.\nYou are welcome.\n"
    assert brain.questions == ["How is the build?", "Thanks"]
    assert brain.is_closed


def test_chat_starts_with_an_empty_board(config_path, tmp_path, monkeypatch):
    set_card(tmp_path / BOARD_FOLDER_NAME, "alpha", CardState.ASKS, "Shall I push?")
    monkeypatch.setattr("sys.stdin", io.StringIO("Thanks\n"))

    assert main(["chat"], lambda config: FakeBrain([["You are welcome."]])) == 0

    assert cards(tmp_path / BOARD_FOLDER_NAME) == []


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

    def __init__(self, name: str, *, waiting_lines) -> None:
        FakeChatScreen.created_with_names.append(name)
        self.waiting_lines = waiting_lines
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
    monkeypatch.setattr("jarvia.commands.chat.ChatScreen", FakeChatScreen)
    monkeypatch.setattr(FakeChatScreen, "created_with_names", [])

    assert main(["chat"], lambda config: FakeBrain([])) == 0

    assert FakeChatScreen.created_with_names == (["Friday"] if uses_the_screen else [])


def test_chat_passes_the_settings_to_the_claude_command(
    config_path, tmp_path, fake_claude, monkeypatch, capsys
):
    report_path = tmp_path / "report.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_REPORT", str(report_path))
    monkeypatch.setattr("sys.stdin", io.StringIO("How is the build?\n"))
    config_path.write_text(f'[brain]\ncommand = "{fake_claude}"\nextra_args = ["--made-up"]\n')

    assert main(["chat"]) == 0

    assert capsys.readouterr().out == "It is done.\n"
    start = json.loads(report_path.read_text().splitlines()[0])
    assert start["folder"] == str(tmp_path.resolve())
    guard_arguments = ["--settings", settings_with_guard(tmp_path)]
    plugin_arguments = ["--plugin-dir", str(plugin_folder())]
    assert start["arguments"][-5:] == [*guard_arguments, *plugin_arguments, "--made-up"]


def test_chat_hands_the_character_to_the_brain_factory(config_path, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    config_path.write_text('[brain]\n[character]\nname = "Ada"\naddress = "captain"\n')
    received_characters = []

    def create_brain(config):
        character = config.section(CharacterConfig)
        received_characters.append((character.name, character.address))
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
        f'[brain]\ncommand = "{fake_claude}"\n[character]\nname = "Ada"\naddress = "captain"\n'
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
        '[brain]\n[character]\naddress = "captain"\n'
        "[conversation]\nacknowledge_after_seconds = 0.02\n"
    )

    assert main(["chat"], lambda config: WaitingBrain([["It is done."]])) == 0

    acknowledgement, answer = output.getvalue().splitlines()
    assert acknowledgement in [wording.format(address="captain") for wording in ACKNOWLEDGEMENTS]
    assert answer == "It is done."


def test_chat_reads_the_config_file_named_on_the_command_line(config_path, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    other_path = tmp_path / "other.toml"
    other_path.write_text('[brain]\ncommand = "other"\n')
    received_commands = []

    def create_brain(config):
        received_commands.append(config.section(BrainConfig).command)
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
    monkeypatch.setattr("jarvia.commands._conversation.GitHubWatch", FakeGitHubWatch)
    monkeypatch.setattr(FakeGitHubWatch, "created", created)
    return created


def test_chat_speaks_the_notices_of_all_sources_and_logs_them(
    config_path, tmp_path, monkeypatch, created_watches
):
    config_path.write_text(
        '[brain]\n[watch]\nrepositories = ["ada/engine"]\nlabels = ["done"]\nevery_seconds = 45\n'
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
    threads_folder = tmp_path / "threads"
    updates = [line.text for line in lines_of(threads_folder, "updates", 10)]
    assert sorted(updates) == sorted(["hello", "engine: issue 1, Add gears, needs you."])
    assert [line.text for line in lines_of(threads_folder, "general", 10)] == [
        "The build is done."
    ]


def test_chat_without_repositories_does_not_watch_github(config_path, monkeypatch, created_watches):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    assert main(["chat"], lambda config: FakeBrain([])) == 0

    assert created_watches == []


def test_the_first_chat_starts_the_brain_in_a_new_helper_folder(made_up_home, monkeypatch, capsys):
    folder = made_up_home / "jarvia-helper"
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    brain = FakeBrain([["A new machine."]])

    def create_brain(config):
        assert (folder / "CLAUDE.md").is_file()
        assert (folder / "config.toml").is_file()
        return brain

    assert main(["chat"], create_brain) == 0

    output = capsys.readouterr()
    assert output.out == "A new machine.\n"
    assert output.err == f"Created the helper folder {folder}.\n"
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
    monkeypatch.setenv("JARVIA_HOME", str(folder))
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
    assert example == example_config()


@pytest.mark.parametrize("options", [[], ["--config", "other.toml"]])
def test_chat_with_a_wrong_helper_folder_names_the_variable(monkeypatch, capsys, options):
    monkeypatch.setenv("JARVIA_HOME", "made-up/helper")

    def create_brain(config):
        pytest.fail("the brain was created without its folder")

    assert main(["chat", *options], create_brain) == 2

    assert capsys.readouterr() == (
        "",
        'JARVIA_HOME must start with "/" or "~/": "made-up/helper"\n',
    )


def test_chat_says_once_that_the_settings_are_in_the_old_place(
    config_path, old_config_path, monkeypatch, capsys
):
    monkeypatch.setattr("sys.stdin", io.StringIO("Hello\n"))
    received_addresses = []

    def create_brain(config):
        received_addresses.append(config.section(CharacterConfig).address)
        return FakeBrain([["One."]])

    assert main(["chat"], create_brain) == 0

    assert capsys.readouterr().err == (
        f"Your settings are still in {old_config_path}. Move them to {config_path}; "
        "the old file is not read any more.\n"
    )
    assert received_addresses == ["sir"]
    assert old_config_path.read_text() == '[character]\naddress = "captain"\n'
    assert config_path.read_text() == "[brain]\n"

import contextlib
import io
import os
import subprocess
import sys
import time
from datetime import datetime

import pytest

from fakes import FakeBrain
from jarvia.claude_router import RouterUnavailable
from jarvia.cli import main
from jarvia.commands import _conversation
from jarvia.commands._conversation import ROUTER_UNAVAILABLE_NOTE
from jarvia.conversation import FAILED_ANSWERS
from jarvia.heard_log import HeardLog
from jarvia.phrases import ACKNOWLEDGEMENTS
from jarvia.router import Route
from jarvia.session_board import CardState, LocalActivity, LocalSession, set_card
from jarvia.session_ending import EndResult
from jarvia.start_line import BACK_LINES
from jarvia.threads import THREADS_FOLDER_NAME, LineAuthor, add_line, lines_of
from jarvia.update.watcher import OwnerActivity


def test_run_tells_the_update_watcher_when_the_owner_speaks(config_path, desk, monkeypatch):
    events = []
    watched_activities = []

    class RecordingActivity(OwnerActivity):
        def owner_spoke(self):
            events.append("spoke")

        def answer_ended(self):
            events.append("answered")

    @contextlib.contextmanager
    def recording_updates(config, speaker, speaking, activity):
        watched_activities.append(activity)
        yield

    monkeypatch.setattr("jarvia.commands.run.OwnerActivity", RecordingActivity)
    monkeypatch.setattr("jarvia.commands.run.updating_by_itself", recording_updates)
    desk.utterances = ["How is the build?"]

    assert main(["run"], lambda config, _: FakeBrain([["It is done."]])) == 0

    assert events[:3] == ["answered", "spoke", "answered"]
    assert [type(activity) for activity in watched_activities] == [RecordingActivity]


def test_run_continues_the_last_helper_session(config_path, tmp_path, desk):
    received_session_files = []

    def create_brain(config, session_file):
        received_session_files.append(session_file)
        return FakeBrain([])

    assert main(["run"], create_brain) == 0
    assert received_session_files == [tmp_path / ".jarvia" / "helper-session"]


def test_chat_and_run_hold_the_same_conversation(config_path, tmp_path, monkeypatch, desk):
    # Without the router: only `run` has a connection, so only `run` would get its reflex.
    config_path.write_text(
        config_path.read_text()
        + '[character]\nname = "Friday"\naddress = "boss"\n[router]\nenabled = false\n'
    )
    conversations = []

    def recording_run_conversation(listener, brain, speaker, **settings):
        settings["speaking"] = settings["speaking"] is not None
        settings["acknowledgement"] = settings["acknowledgement"]()
        conversations.append(settings)

    monkeypatch.setattr(
        "jarvia.commands._conversation.run_conversation", recording_run_conversation
    )
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    assert main(["chat"], lambda config, _: FakeBrain([])) == 0
    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    chat_conversation, run_conversation = conversations
    chat_acknowledgement = chat_conversation.pop("acknowledgement")
    run_acknowledgement = run_conversation.pop("acknowledgement")
    assert run_conversation == chat_conversation
    boss_acknowledgements = [wording.format(address="boss") for wording in ACKNOWLEDGEMENTS]
    assert chat_acknowledgement in boss_acknowledgements
    assert run_acknowledgement in boss_acknowledgements
    assert desk.names_and_folders == [("Friday", tmp_path)]


def test_run_answers_in_the_window_and_closes_the_brain(config_path, tmp_path, desk):
    desk.utterances = ["How is the build?"]
    brain = FakeBrain([["It is done. Tests", " pass."]])

    assert main(["run"], lambda config, _: brain) == 0

    back_line, *answer = desk.windows[0].spoken
    assert back_line in BACK_LINES
    assert answer == ["It is done.", "Tests pass."]
    assert brain.questions == ["How is the build?"]
    assert brain.is_closed


def test_a_line_while_connected_goes_to_the_session_through_the_brain(config_path, desk):
    desk.connected_before_the_conversation = "alpha"
    desk.utterances = ["Run the tests."]
    brain = FakeBrain([["Sent."]])

    assert main(["run"], lambda config, _: brain) == 0

    assert brain.questions == ["[to session alpha] Run the tests."]


def test_while_connected_going_back_ends_the_connection_and_a_task_reaches_the_session(
    config_path, desk, router
):
    desk.connected_before_the_conversation = "alpha"
    desk.utterances = ["run the tests again", "go back to Jarvia"]
    router.routes = [Route("session"), Route("back")]
    brain = FakeBrain([["Sent."]])

    assert main(["run"], lambda config, _: brain) == 0

    assert brain.questions == ["[to session alpha] run the tests again"]
    assert desk.connection.connected_to is None
    assert router.is_started
    assert router.is_closed


def test_the_tidy_pass_runs_during_the_conversation(config_path, desk, thread_tidyings):
    config_path.write_text("[tidy]\nevery_minutes = 2\n")

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    [tidying] = thread_tidyings
    assert tidying.every_seconds == 120
    assert tidying.folder == config_path.parent / "threads"
    assert tidying.was_started
    assert not tidying.is_running


def test_with_tidy_off_no_tidy_pass_starts(config_path, desk, thread_tidyings):
    config_path.write_text("[tidy]\nenabled = false\n")

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert thread_tidyings == []


def test_with_the_router_off_no_router_starts(config_path, desk, router):
    config_path.write_text("[router]\nenabled = false\n")
    desk.connected_before_the_conversation = "alpha"
    desk.utterances = ["go back to Jarvia"]
    brain = FakeBrain([["Sent."]])

    assert main(["run"], lambda config, _: brain) == 0

    assert brain.questions == ["[to session alpha] go back to Jarvia"]
    assert not router.is_started
    assert router.questions == []


def test_a_router_that_cannot_start_leaves_a_note_and_the_conversation_goes_on(
    config_path, desk, router, monkeypatch
):
    def failing_start():
        raise RouterUnavailable("Could not start claude")

    monkeypatch.setattr(router, "start", failing_start)
    desk.connected_before_the_conversation = "alpha"
    desk.utterances = ["go back to Jarvia"]
    brain = FakeBrain([["Sent."]])

    assert main(["run"], lambda config, _: brain) == 0

    assert desk.windows[0].notes == [ROUTER_UNAVAILABLE_NOTE]
    assert brain.questions == ["[to session alpha] go back to Jarvia"]


def test_chat_has_no_connection(config_path, monkeypatch, router):
    monkeypatch.setattr("sys.stdin", io.StringIO("Run the tests.\n"))
    brain = FakeBrain([["Done."]])

    assert main(["chat"], lambda config, _: brain) == 0

    assert brain.questions == ["Run the tests."]
    # The router only picks the thread: without a connection, there is no route to ask.
    assert router.questions == []


def test_the_talk_of_chat_is_filed_in_the_thread_that_the_router_picks(
    config_path, tmp_path, monkeypatch, router
):
    monkeypatch.setattr("sys.stdin", io.StringIO("Read me the mail.\nAnswer her.\n"))
    router.thread_titles = ["mail", "mail"]
    brain = FakeBrain([["Ada writes."], ["Sent."]])

    assert main(["chat"], lambda config, _: brain) == 0

    assert brain.questions[0] == "Read me the mail."
    assert brain.questions[1].startswith("[thread: mail]\n")
    assert brain.questions[1].endswith("[now]\nAnswer her.")
    assert [line.text for line in lines_of(tmp_path / "threads", "mail", 10)] == [
        "Read me the mail.",
        "Ada writes.",
        "Answer her.",
        "Sent.",
    ]


def test_with_the_router_off_all_talk_is_in_general(config_path, tmp_path, monkeypatch, router):
    config_path.write_text("[router]\nenabled = false\n")
    monkeypatch.setattr("sys.stdin", io.StringIO("Read me the mail.\n"))
    brain = FakeBrain([["Ada writes."]])

    assert main(["chat"], lambda config, _: brain) == 0

    assert brain.questions == ["Read me the mail."]
    assert [line.text for line in lines_of(tmp_path / "threads", "general", 10)] == [
        "Read me the mail.",
        "Ada writes.",
    ]
    assert router.thread_questions == []


def test_a_line_for_the_connected_session_is_filed_in_its_thread(
    config_path, tmp_path, desk, router
):
    desk.connected_before_the_conversation = "alpha"
    desk.utterances = ["Run the tests."]
    brain = FakeBrain([["Sent."]])

    assert main(["run"], lambda config, _: brain) == 0

    assert brain.questions == ["[to session alpha] Run the tests."]
    assert [line.text for line in lines_of(tmp_path / "threads", "session alpha", 10)] == [
        "Run the tests.",
        "Sent.",
    ]
    assert router.thread_questions == []


def test_run_gives_the_window_the_board_and_the_threads(config_path, tmp_path, desk):
    assert main(["run"], lambda config, _: FakeBrain([])) == 0
    set_card(tmp_path / "board", "alpha", CardState.ASKS, "Delete the old copies?")
    threads_folder = tmp_path / THREADS_FOLDER_NAME
    add_line(threads_folder, "mail", LineAuthor.NOTICE, "Two new mails.", datetime(2030, 5, 1, 9))
    for minute in range(35):
        add_line(
            threads_folder,
            "session alpha",
            LineAuthor.NOTICE,
            f"Step {minute}.",
            datetime(2030, 5, 1, 14, minute),
        )

    assert [card.session_name for card in desk.session_cards()] == ["alpha"]
    assert [thread.title for thread in desk.thread_list()] == ["session alpha", "mail"]
    alpha_lines = desk.thread_lines("session alpha")
    assert len(alpha_lines) == 30
    assert alpha_lines[-1].text == "Step 34."

    desk.delete_thread("session alpha")

    assert [thread.title for thread in desk.thread_list()] == ["mail"]


def _board_and_threads_with_alpha(tmp_path):
    set_card(tmp_path / "board", "alpha", CardState.IDLE)
    set_card(tmp_path / "board", "beta", CardState.IDLE)
    threads_folder = tmp_path / THREADS_FOLDER_NAME
    said_at = datetime(2030, 5, 1, 9)
    for title in ("session alpha", "session beta", "mail", "general"):
        add_line(threads_folder, title, LineAuthor.NOTICE, "Done.", said_at)


def _end_session_giving(result, monkeypatch):
    calls = []

    def fake_end_session(name, command, own_folders):
        calls.append((name, command, list(own_folders)))
        return result

    monkeypatch.setattr("jarvia.commands.run.end_session", fake_end_session)
    return calls


def _titles_and_names(desk):
    titles = [thread.title for thread in desk.thread_list()]
    names = [card.session_name for card in desk.session_cards()]
    return sorted(titles), sorted(names)


def test_deleting_a_stopped_session_removes_its_card_and_its_thread(
    config_path, tmp_path, desk, monkeypatch
):
    calls = _end_session_giving(EndResult.STOPPED, monkeypatch)
    assert main(["run"], lambda config, _: FakeBrain([])) == 0
    _board_and_threads_with_alpha(tmp_path)

    note = desk.delete_session("alpha")

    assert note == ""
    [(name, command, own_folders)] = calls
    assert (name, command) == ("alpha", "claude")
    assert tmp_path in own_folders
    assert len(own_folders) == 2
    assert _titles_and_names(desk) == (["general", "mail", "session beta"], ["beta"])


def test_a_session_that_could_not_be_stopped_keeps_its_card_and_its_thread(
    config_path, tmp_path, desk, monkeypatch
):
    _end_session_giving(EndResult.COULD_NOT_STOP, monkeypatch)
    assert main(["run"], lambda config, _: FakeBrain([])) == 0
    _board_and_threads_with_alpha(tmp_path)

    note = desk.delete_session("alpha")

    assert note == "I could not stop alpha, so I left it on the list."
    assert _titles_and_names(desk) == (
        ["general", "mail", "session alpha", "session beta"],
        ["alpha", "beta"],
    )


def test_a_session_of_another_machine_loses_card_and_thread_and_gives_a_note(
    config_path, tmp_path, desk, monkeypatch
):
    _end_session_giving(EndResult.NOT_ON_THIS_MACHINE, monkeypatch)
    assert main(["run"], lambda config, _: FakeBrain([])) == 0
    _board_and_threads_with_alpha(tmp_path)

    note = desk.delete_session("alpha")

    assert note == (
        "alpha does not run on this machine, so I could not stop it. It may come back on the list."
    )
    assert _titles_and_names(desk) == (["general", "mail", "session beta"], ["beta"])


def test_run_gives_the_window_the_screenshots_folder_and_removes_old_pictures(
    config_path, tmp_path, desk
):
    screenshots_folder = tmp_path / ".jarvia" / "screenshots"
    screenshots_folder.mkdir(parents=True)
    old_picture = screenshots_folder / "old.png"
    old_picture.write_bytes(b"")
    eight_days_ago = time.time() - 8 * 24 * 60 * 60
    os.utime(old_picture, (eight_days_ago, eight_days_ago))

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert desk.screenshots_folder == screenshots_folder
    assert not old_picture.exists()


def test_current_thread_list_returns_nothing_when_the_folder_cannot_be_read(
    config_path, desk, monkeypatch
):
    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    def unreadable_threads(*arguments):
        raise PermissionError("not allowed")

    monkeypatch.setattr(_conversation, "threads", unreadable_threads)
    monkeypatch.setattr(_conversation, "lines_of", unreadable_threads)

    assert desk.thread_list() == []
    assert desk.thread_lines("mail") == []


def test_an_unreadable_board_gives_the_window_no_cards(config_path, desk, monkeypatch):
    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    def unreadable_board(folder):
        raise PermissionError("not allowed")

    monkeypatch.setattr(_conversation, "cards", unreadable_board)

    assert desk.session_cards() == []


def test_run_reports_a_failing_brain_to_the_window(config_path, desk):
    desk.utterances = ["How is the build?"]

    assert main(["run"], lambda config, _: FakeBrain([[RuntimeError("the brain died")]])) == 0

    window = desk.windows[0]
    assert window.brain_failures == 1
    back_line, failure_line = window.spoken
    assert back_line in BACK_LINES
    assert failure_line in FAILED_ANSWERS


def test_run_with_a_wrong_config_shows_the_error_and_fails(config_path, desk):
    config_path.write_text("[brain\n")

    def create_brain(config, session_file):
        pytest.fail("the brain was created with a wrong config")

    assert main(["run"], create_brain) == 2

    [error] = desk.errors
    assert "not valid TOML" in error
    assert desk.windows == []


def test_a_second_run_shows_the_first_window_and_succeeds(config_path, desk, capsys):
    desk.another_jarvia_runs = True

    def create_brain(config, session_file):
        pytest.fail("a second Jarvia started a brain")

    assert main(["run"], create_brain) == 0

    assert capsys.readouterr().out == "Jarvia is already running.\n"
    assert desk.show_requests == 1
    assert desk.windows == []


def test_run_starts_when_no_other_jarvia_runs(config_path, desk, capsys):
    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert "already running" not in capsys.readouterr().out
    assert len(desk.windows) == 1
    assert desk.start_notes == [None]


def test_run_says_in_the_window_that_the_settings_are_in_the_old_place(
    config_path, old_config_path, desk
):
    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert desk.start_notes == [
        f"Your settings are still in {old_config_path}. Move them to {config_path}; "
        "the old file is not read any more."
    ]


VOICE_PACKAGES = ("sounddevice", "onnxruntime", "pywhispercpp", "piper")


def test_with_the_voice_off_run_imports_no_voice_package(tmp_path):
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        "from jarvia.commands.run import ears_and_mouth_of\n"
        "from jarvia.config import load_config\n"
        "config = load_config(Path(sys.argv[1]))\n"
        "from types import SimpleNamespace\n"
        "window = SimpleNamespace(say=lambda text: None)\n"
        "assert ears_and_mouth_of(config, Path(sys.argv[1]), window) is window\n"
        f"loaded = [name for name in {VOICE_PACKAGES!r} if name in sys.modules]\n"
        "print(loaded)\n"
    )
    config_file = tmp_path / "config.toml"
    config_file.write_text("[voice]\nenabled = false\n")

    result = subprocess.run(
        [sys.executable, "-c", script, str(config_file)],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "[]"


def test_with_the_voice_on_run_hears_through_the_headset(config_path, desk, monkeypatch):
    config_path.write_text("[brain]\n[voice]\nenabled = true\n")
    headset_windows = []
    watched_paths = []
    start_lines = []

    heard_logs = []

    def fake_start_headset(config, watched_path, window, heard_log, start_line=None):
        heard_logs.append(heard_log)
        headset_windows.append(window)
        watched_paths.append(watched_path)
        start_lines.append(start_line)
        return window

    monkeypatch.setattr("jarvia.desk.headset.start_headset", fake_start_headset)
    desk.utterances = ["How is the build?"]

    assert main(["run"], lambda config, _: FakeBrain([["It is done."]])) == 0

    assert headset_windows == desk.windows
    assert watched_paths == [config_path]
    [heard_log] = heard_logs
    assert isinstance(heard_log, HeardLog)
    [start_line] = start_lines
    assert start_line in BACK_LINES
    assert "It is done." in desk.windows[0].spoken
    # The headset says the start line itself, so the window does not get it from `run`.
    assert not set(BACK_LINES) & set(desk.windows[0].spoken)


def test_with_the_voice_off_run_says_once_that_it_is_back(config_path, desk):
    config_path.write_text("[brain]\n[voice]\nenabled = false\n")

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    back_lines_spoken = [line for line in desk.windows[0].spoken if line in BACK_LINES]
    assert len(back_lines_spoken) == 1


def test_run_asks_for_the_session_list_while_the_window_is_visible(
    config_path, desk, session_list_refreshes
):
    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    (refresh,) = session_list_refreshes
    assert refresh.every_seconds == 5 * 60
    assert refresh.is_wanted() is False
    desk.windows[0].is_visible = True
    assert refresh.is_wanted() is True
    assert not refresh.is_running


def test_with_helper_every_minutes_0_jarvia_never_asks_for_the_session_list(
    config_path, desk, session_list_refreshes
):
    config_path.write_text("[sessions]\nhelper_every_minutes = 0\n")

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert session_list_refreshes == []


def test_run_puts_the_sessions_of_this_machine_on_the_board(
    config_path, tmp_path, desk, monkeypatch
):
    config_path.write_text('[brain]\ncommand = "my-claude"\n')
    reads = []

    def read_local_sessions(command):
        reads.append(command)
        return [
            LocalSession("alpha", "/work/alpha", LocalActivity.QUIET),
            LocalSession("own helper", str(tmp_path), LocalActivity.BUSY),
        ]

    monkeypatch.setattr("jarvia.commands._conversation.read_local_sessions", read_local_sessions)

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert reads[0] == "my-claude"
    assert [card.session_name for card in desk.session_cards()] == ["alpha"]


def test_with_local_every_seconds_0_jarvia_never_reads_this_machine(config_path, desk, monkeypatch):
    config_path.write_text("[sessions]\nlocal_every_seconds = 0\n")
    reads = []
    monkeypatch.setattr(
        "jarvia.commands._conversation.read_local_sessions",
        lambda *args, **kwargs: reads.append(args),
    )

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert reads == []


def test_the_menus_type_into_terminals_only_on_linux(monkeypatch):
    from jarvia.commands.run import terminal_session_models
    from jarvia.terminal_typing import SessionTyping

    monkeypatch.setattr(sys, "platform", "darwin")
    assert terminal_session_models("claude") is None

    monkeypatch.setattr(sys, "platform", "linux")
    assert isinstance(terminal_session_models("claude"), SessionTyping)

import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from jarvia.session_text import (
    SessionTextLine,
    SessionTextWatch,
    TextKind,
    claude_folder,
    find_session_file,
    newest_model_of,
    text_lines_of,
)

FIXTURE = Path(__file__).parent / "fixtures" / "session_text" / "alpha.jsonl"
SESSION_ID = "11111111-1111-4111-8111-111111111111"
WAIT_SECONDS = 2


def fixture_lines() -> list[SessionTextLine]:
    return text_lines_of(FIXTURE.read_text().splitlines())


def local_time(iso_text: str) -> datetime:
    return datetime.fromisoformat(iso_text).replace(tzinfo=UTC).astimezone()


def user_line(text: str, **extra: object) -> str:
    return json.dumps({"type": "user", "message": {"content": text}, **extra})


def answer_line(text: str) -> str:
    block = {"type": "text", "text": text}
    return json.dumps({"type": "assistant", "message": {"content": [block]}})


def tool_line(name: str, tool_input: dict) -> str:
    block = {"type": "tool_use", "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "message": {"content": [block]}})


def test_an_owner_line_and_an_answer_become_text_lines_in_order():
    lines = fixture_lines()

    assert lines[0] == SessionTextLine(
        TextKind.OWNER, local_time("2027-01-01T09:00:00"), "How is the build?"
    )
    assert lines[2] == SessionTextLine(
        TextKind.SESSION,
        local_time("2027-01-01T09:00:09"),
        "The build is green. Run it so:\n```\nscripts/test.sh\n```",
    )


def _answer_by(model: object, text: str = "Done.") -> str:
    block = {"type": "text", "text": text}
    return json.dumps({"type": "assistant", "message": {"model": model, "content": [block]}})


def _steps_by(model: str) -> str:
    block = {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}
    return json.dumps({"type": "assistant", "message": {"model": model, "content": [block]}})


def test_the_newest_answer_names_the_model():
    lines = text_lines_of(
        [_answer_by("claude-opus-5-5"), user_line("Again."), _answer_by("claude-sonnet-5-5")]
    )

    assert newest_model_of(lines) == "claude-sonnet-5-5"


def test_a_steps_line_keeps_the_model_of_its_newest_step():
    lines = text_lines_of([_steps_by("claude-opus-5-5"), _steps_by("claude-sonnet-5-5")])

    assert len(lines) == 1
    assert newest_model_of(lines) == "claude-sonnet-5-5"


def test_a_synthetic_line_or_one_without_a_model_names_no_model():
    lines = text_lines_of(
        [_answer_by("claude-haiku-5-5"), _answer_by("<synthetic>"), answer_line("Hi.")]
    )

    assert newest_model_of(lines) == "claude-haiku-5-5"
    assert newest_model_of(text_lines_of([answer_line("Hi."), _answer_by(7)])) == ""


def test_a_peer_message_is_a_message_line():
    lines = fixture_lines()

    assert lines[3] == SessionTextLine(
        TextKind.MESSAGE, local_time("2027-01-01T09:01:00"), "Please run the tests again."
    )


def test_meta_lines_tag_lines_and_sidechain_lines_give_nothing():
    texts = [line.text for line in fixture_lines()]

    assert "Caveat: a note for the model." not in texts
    assert not any("system-reminder" in text for text in texts)
    assert "A helper agent speaks." not in texts
    assert "A task ended." not in texts


def test_thinking_and_tool_results_give_nothing():
    texts = [line.text for line in fixture_lines()]

    assert "Let me look." not in texts
    assert "example.py" not in texts


def test_three_tool_calls_in_a_row_give_one_steps_line_with_the_last():
    lines = fixture_lines()

    assert lines[1] == SessionTextLine(
        TextKind.STEPS, local_time("2027-01-01T09:00:04"), "3 steps, last: Edit: src/example.py"
    )


def test_one_tool_call_gives_one_step_and_the_input_is_cut_to_one_short_line():
    long_command = "echo " + "x" * 100 + "\nsecond line"

    [one] = text_lines_of([tool_line("Bash", {"description": "Run the tests"})])
    [cut] = text_lines_of([tool_line("Bash", {"command": long_command})])
    [bare] = text_lines_of([tool_line("Glob", {})])

    assert one.text == "1 step: Bash: Run the tests"
    assert cut.text == "1 step: Bash: " + ("echo " + "x" * 100)[:80]
    assert bare.text == "1 step: Glob"


def test_a_line_between_tool_calls_starts_a_new_steps_line():
    lines = text_lines_of(
        [tool_line("Read", {"file_path": "a.py"}), answer_line("Done."), tool_line("Glob", {})]
    )

    assert [line.text for line in lines] == ["1 step: Read: a.py", "Done.", "1 step: Glob"]


def test_a_broken_line_and_an_unknown_type_are_skipped():
    lines = fixture_lines()

    assert len(lines) == 4
    assert text_lines_of(["", "[1, 2]", '"text"', "{not json", '{"type": "user"}']) == []
    odd_blocks = '{"type": "user", "message": {"content": [3, {"type": "text"}]}}'
    assert text_lines_of([odd_blocks]) == []


def test_an_empty_text_gives_nothing():
    assert text_lines_of([user_line("   "), answer_line("")]) == []


def test_find_session_file_finds_the_file_in_any_project_folder(tmp_path):
    session_file = tmp_path / "projects" / "-work-alpha" / f"{SESSION_ID}.jsonl"
    session_file.parent.mkdir(parents=True)
    session_file.write_text("")
    (tmp_path / "projects" / "-work-beta").mkdir()

    assert find_session_file(SESSION_ID, tmp_path) == session_file
    assert find_session_file("22222222-2222-4222-8222-222222222222", tmp_path) is None


def test_find_session_file_refuses_an_id_with_other_characters(tmp_path):
    session_file = tmp_path / "projects" / "-work-alpha" / "abc.jsonl"
    session_file.parent.mkdir(parents=True)
    session_file.write_text("")

    assert find_session_file("*", tmp_path) is None
    assert find_session_file("../-work-alpha/abc", tmp_path) is None
    assert find_session_file("", tmp_path) is None


def test_the_claude_folder_follows_the_environment_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    assert claude_folder() == tmp_path

    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert claude_folder() == Path.home() / ".claude"


class Arrivals:
    """Collects what the watch hands over, from the watch's thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.calls: list[list[SessionTextLine] | None] = []

    def __call__(self, lines: list[SessionTextLine] | None) -> None:
        with self._lock:
            self.calls.append(lines)

    def wait_for(self, count: int) -> None:
        self.wait_until(lambda: len(self.calls) >= count)

    def wait_until(self, condition) -> None:
        deadline = time.monotonic() + WAIT_SECONDS
        while not condition():
            assert time.monotonic() < deadline, "the watch gave nothing in time"
            time.sleep(0.01)

    def last_texts(self) -> list[str]:
        return [line.text for line in self.calls[-1]]


def started_watch(session_file: Path | None, arrivals: Arrivals) -> SessionTextWatch:
    watch = SessionTextWatch(lambda session_name: session_file, every_seconds=0.01)
    watch.start("alpha", arrivals)
    return watch


def test_the_watch_gives_the_lines_at_the_start():
    arrivals = Arrivals()
    watch = started_watch(FIXTURE, arrivals)
    try:
        arrivals.wait_for(1)
    finally:
        watch.stop()

    assert arrivals.calls[0] == fixture_lines()


def test_the_watch_gives_none_without_a_file():
    arrivals = Arrivals()
    watch = started_watch(None, arrivals)
    try:
        arrivals.wait_for(1)
    finally:
        watch.stop()

    assert arrivals.calls == [None]


def test_the_watch_reads_only_what_was_added(tmp_path):
    session_file = tmp_path / "alpha.jsonl"
    session_file.write_text(user_line("First.") + "\n")
    arrivals = Arrivals()
    watch = started_watch(session_file, arrivals)
    try:
        arrivals.wait_for(1)
        # Changing what was read before shows that the watch does not read it again.
        with session_file.open("r+") as opened:
            opened.write(user_line("Xxxxx.") + "\n" + answer_line("Second.") + "\n")
        arrivals.wait_for(2)
    finally:
        watch.stop()

    assert arrivals.last_texts() == ["First.", "Second."]


def test_the_watch_waits_for_the_end_of_a_half_written_line(tmp_path):
    session_file = tmp_path / "alpha.jsonl"
    whole_line = answer_line("A long answer.")
    session_file.write_text(user_line("First.") + "\n" + whole_line[:10])
    arrivals = Arrivals()
    watch = started_watch(session_file, arrivals)
    try:
        arrivals.wait_for(1)
        time.sleep(0.05)
        assert len(arrivals.calls) == 1
        with session_file.open("a") as opened:
            opened.write(whole_line[10:] + "\n")
        arrivals.wait_for(2)
    finally:
        watch.stop()

    assert arrivals.last_texts() == ["First.", "A long answer."]


def test_the_watch_starts_over_when_the_file_shrank(tmp_path):
    session_file = tmp_path / "alpha.jsonl"
    session_file.write_text(user_line("First.") + "\n" + user_line("Second.") + "\n")
    arrivals = Arrivals()
    watch = started_watch(session_file, arrivals)
    try:
        arrivals.wait_for(1)
        session_file.write_text(user_line("New.") + "\n")
        # Between the cut and the write, the watch may see an empty file first.
        arrivals.wait_until(lambda: arrivals.last_texts() == ["New."])
    finally:
        watch.stop()


def test_the_watch_keeps_the_last_lines_only(tmp_path, monkeypatch):
    monkeypatch.setattr("jarvia.session_text.MOST_TEXT_LINES", 2)
    session_file = tmp_path / "alpha.jsonl"
    session_file.write_text("".join(user_line(f"Line {n}.") + "\n" for n in range(4)))
    arrivals = Arrivals()
    watch = started_watch(session_file, arrivals)
    try:
        arrivals.wait_for(1)
    finally:
        watch.stop()

    assert arrivals.last_texts() == ["Line 2.", "Line 3."]


def test_nothing_arrives_after_stop(tmp_path):
    session_file = tmp_path / "alpha.jsonl"
    session_file.write_text(user_line("First.") + "\n")
    arrivals = Arrivals()
    watch = started_watch(session_file, arrivals)
    arrivals.wait_for(1)

    watch.stop()
    with session_file.open("a") as opened:
        opened.write(user_line("Second.") + "\n")
    time.sleep(0.1)

    assert len(arrivals.calls) == 1


def test_a_new_start_ends_the_watch_before_it(tmp_path):
    first_arrivals = Arrivals()
    second_arrivals = Arrivals()
    watch = SessionTextWatch(lambda session_name: FIXTURE, every_seconds=0.01)
    watch.start("alpha", first_arrivals)
    first_arrivals.wait_for(1)

    watch.start("beta", second_arrivals)
    second_arrivals.wait_for(1)
    watch.stop()

    assert len(first_arrivals.calls) == 1

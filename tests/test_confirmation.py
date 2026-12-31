import json
import stat

import pytest

from jarvia.confirmation import Confirmations, is_yes, record_utterance

REMOVE_A_FILE = {"tool": "Bash", "input": {"command": "rm made-up.txt"}, "folder": "/made-up"}
REMOVE_ANOTHER_FILE = {**REMOVE_A_FILE, "input": {"command": "rm other.txt"}}


class FakeClock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def confirmations(tmp_path, clock):
    return Confirmations(tmp_path, clock)


@pytest.fixture
def owner_says(tmp_path, clock):
    def say(utterance):
        clock.now += 1
        record_utterance(tmp_path, utterance, clock)

    return say


@pytest.mark.parametrize(
    "utterance",
    [
        "yes",
        "Yes, please.",
        "yeah",
        "Yep!",
        "do it",
        "Go ahead, Jarvia.",
        "go on",
        "ok",
        "Okay.",
        "sure",
        "please do",
        "Confirmed.",
        "ja, bitte",
        "mach das",
        "Sì.",
        "si\u0300",
        "si",
        "vai",
    ],
)
def test_a_yes(utterance):
    assert is_yes(utterance)


@pytest.mark.parametrize(
    "utterance",
    [
        "",
        "...",
        "no",
        "yes, but do not remove the second one",
        "yes, no, wait",
        "ok stop",
        "yes, don't",
        "yes, don’t",
        "ja, aber nicht jetzt",
        "sì, non farlo",
        "nein",
        "what would that remove?",
        "do that later",
        "go",
        "yesterday",
        "I said yes",
        "please",
    ],
)
def test_anything_else_is_no_yes(utterance):
    assert not is_yes(utterance)


def test_a_yes_after_the_refusal_allows_the_action_once(confirmations, owner_says):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    assert not confirmations.has_yes_for(REMOVE_A_FILE)
    owner_says("yes")

    assert confirmations.has_yes_for(REMOVE_A_FILE)
    confirmations.use_up_yes()
    assert not confirmations.has_yes_for(REMOVE_A_FILE)


def test_two_calls_at_the_same_moment_cannot_both_use_the_yes(confirmations, owner_says):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    owner_says("yes")
    confirmations.use_up_yes()

    with pytest.raises(FileNotFoundError):
        confirmations.use_up_yes()


def test_a_yes_counts_only_for_the_action_that_waits(confirmations, owner_says):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    owner_says("yes")

    assert not confirmations.has_yes_for(REMOVE_ANOTHER_FILE)
    assert not confirmations.has_yes_for({**REMOVE_A_FILE, "folder": "/elsewhere"})


def test_a_newer_action_replaces_the_one_that_waits(confirmations, owner_says):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    confirmations.wait_for_yes(REMOVE_ANOTHER_FILE)
    owner_says("yes")

    assert not confirmations.has_yes_for(REMOVE_A_FILE)
    assert confirmations.has_yes_for(REMOVE_ANOTHER_FILE)


def test_a_yes_from_before_the_refusal_does_not_count(confirmations, owner_says, clock):
    owner_says("yes")
    confirmations.wait_for_yes(REMOVE_A_FILE)
    assert not confirmations.has_yes_for(REMOVE_A_FILE)

    clock.now += 1
    assert not confirmations.has_yes_for(REMOVE_A_FILE)


def test_only_the_last_words_of_the_owner_count(confirmations, owner_says):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    owner_says("yes")
    owner_says("no, wait")

    assert not confirmations.has_yes_for(REMOVE_A_FILE)


def test_an_action_waits_for_five_minutes(confirmations, owner_says, clock):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    refused_at = clock.now
    owner_says("yes")

    clock.now = refused_at + 300
    assert confirmations.has_yes_for(REMOVE_A_FILE)
    clock.now = refused_at + 301
    assert not confirmations.has_yes_for(REMOVE_A_FILE)


@pytest.mark.parametrize("file_name", ["pending.json", "last-utterance.json"])
@pytest.mark.parametrize("content", [b"", b"{", b"[]", b"{}", b"\xff", b'{"time": "x"}'])
def test_a_broken_file_is_no_yes(file_name, content, confirmations, owner_says, tmp_path):
    confirmations.wait_for_yes(REMOVE_A_FILE)
    owner_says("yes")
    (tmp_path / ".jarvia" / file_name).write_bytes(content)

    assert not confirmations.has_yes_for(REMOVE_A_FILE)


def test_what_the_owner_said_stays_private(tmp_path, clock):
    record_utterance(tmp_path, "a made up sentence", clock)

    folder = tmp_path / ".jarvia"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert (folder / ".gitignore").read_text() == "*\n"
    assert json.loads((folder / "last-utterance.json").read_text()) == {
        "text": "a made up sentence",
        "time": clock.now,
    }


def test_a_missing_helper_folder_is_not_created(tmp_path, clock):
    with pytest.raises(FileNotFoundError):
        record_utterance(tmp_path / "missing", "yes", clock)


def test_the_log_has_one_short_line_for_each_decision(confirmations, tmp_path):
    confirmations.log("confirm", "Bash", "rm a\nrm b")
    confirmations.log("never", "Read", "x" * 400)

    first_line, second_line = (tmp_path / ".jarvia" / "refused.log").read_text().splitlines()
    assert first_line.endswith(" confirm Bash rm a rm b")
    assert second_line.endswith(" never Read " + "x" * 300)
    assert first_line.startswith("1970-01-1")

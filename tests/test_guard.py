import json
import os
import subprocess
import sys

import pytest

from jarvia.guard import DENY_REASON, decide, settings_with_guard

ALLOWED_ACTIONS = ("wpctl set-volume *", "notify-send *", "jarvia session *")


@pytest.fixture
def helper_folder(tmp_path):
    folder = tmp_path / "made up helper"
    folder.mkdir()
    return folder


def is_allowed(tool_name, tool_input, helper_folder, working_folder=None):
    decision = decide(
        tool_name, tool_input, helper_folder, ALLOWED_ACTIONS, working_folder or helper_folder
    )
    if not decision.is_allowed:
        assert decision.reason == DENY_REASON
    return decision.is_allowed


def command_is_allowed(command, helper_folder, working_folder=None):
    return is_allowed("Bash", {"command": command}, helper_folder, working_folder)


def test_the_deny_reason_tells_the_helper_what_to_say():
    assert DENY_REASON == (
        "This helper may not do that. Tell the owner in one sentence what you wanted to do. "
        "The owner can allow it with a line in allowed-actions.txt in the helper folder."
    )


@pytest.mark.parametrize(
    "tool_name",
    ["Read", "Glob", "Grep", "Skill", "ListAgents", "SendMessage", "Agent", "Task", "TodoWrite"],
)
def test_tools_that_change_nothing_are_allowed(tool_name, helper_folder):
    assert is_allowed(tool_name, {}, helper_folder)


@pytest.mark.parametrize("tool_name", ["WebFetch", "mcp__made_up__send", "read", "", None])
def test_any_other_tool_is_denied(tool_name, helper_folder):
    assert not is_allowed(tool_name, {}, helper_folder)


@pytest.mark.parametrize(
    ("tool_name", "path_key"),
    [("Edit", "file_path"), ("Write", "file_path"), ("NotebookEdit", "notebook_path")],
)
def test_files_may_change_only_inside_the_helper_folder(tool_name, path_key, helper_folder):
    def may_change(path):
        return is_allowed(tool_name, {path_key: str(path)}, helper_folder)

    assert may_change(helper_folder / "CLAUDE.md")
    assert may_change(helper_folder / "projects.txt")
    assert may_change(helper_folder / "new" / "notes.md")
    assert may_change(helper_folder / "new" / ".." / "logbook.md")

    assert not may_change(helper_folder.parent / "test.txt")
    assert not may_change(helper_folder / ".." / "test.txt")
    assert not may_change(f"{helper_folder}-other/test.txt")
    assert not may_change(helper_folder)
    assert not may_change("logbook.md")
    assert not may_change("~/test.txt")


@pytest.mark.parametrize(
    "protected_path",
    [
        "allowed-actions.txt",
        "new/../allowed-actions.txt",
        "Allowed-Actions.txt",
        "sessions/made-up.pid",
        "sessions",
        ".claude/settings.json",
        ".CLAUDE/settings.json",
        "new/.claude/skills/made-up/SKILL.md",
        ".git/config",
        ".git/hooks/pre-commit",
        ".mcp.json",
        "HEAD",
        "new/HEAD",
    ],
)
def test_the_files_that_steer_the_helper_are_protected(protected_path, helper_folder):
    path = f"{helper_folder}/{protected_path}"
    assert not is_allowed("Write", {"file_path": path}, helper_folder)


def test_a_symlink_does_not_lead_out_of_the_helper_folder(helper_folder, tmp_path):
    (helper_folder / "outside").symlink_to(tmp_path)
    (helper_folder / "actions").symlink_to(helper_folder / "allowed-actions.txt")

    for name in ["outside/test.txt", "actions"]:
        path = str(helper_folder / name)
        assert not is_allowed("Write", {"file_path": path}, helper_folder)


def test_the_helper_folder_may_be_a_symlink_itself(helper_folder, tmp_path):
    link = tmp_path / "link"
    link.symlink_to(helper_folder)

    assert is_allowed("Write", {"file_path": str(link / "notes.md")}, link)
    assert is_allowed("Write", {"file_path": str(helper_folder / "notes.md")}, link)


def test_the_target_of_a_linked_list_of_actions_is_protected(helper_folder):
    (helper_folder / "allowed-actions.txt").symlink_to(helper_folder / "real.txt")

    path = str(helper_folder / "real.txt")
    assert not is_allowed("Write", {"file_path": path}, helper_folder)


@pytest.mark.parametrize(
    "first_word",
    [
        "ls",
        "cat",
        "head",
        "tail",
        "wc",
        "grep",
        "rg",
        "sort",
        "uniq",
        "cut",
        "tr",
        "stat",
        "file",
        "pwd",
        "date",
        "whoami",
        "hostname",
        "uname",
        "uptime",
        "which",
        "echo",
        "df",
        "du",
        "free",
        "ps",
        "lscpu",
        "lsblk",
        "lspci",
        "lsusb",
        "sw_vers",
        "system_profiler",
    ],
)
def test_a_command_that_only_reads_is_allowed(first_word, helper_folder):
    assert command_is_allowed(first_word, helper_folder)
    assert command_is_allowed(f"{first_word} -a 'made up'", helper_folder)
    assert not command_is_allowed(f"{first_word}x", helper_folder)
    assert not command_is_allowed(f"sudo {first_word}", helper_folder)


@pytest.mark.parametrize(
    "command",
    [
        "ls *.md",
        "find . -name '*.py' -type f",
        "sysctl -a",
        "sysctl hw.ncpu",
        "git status",
        "git log --oneline -5",
        "git diff --cached",
        "git show HEAD",
        "git branch",
        "git branch -a -v",
        "git branch --list",
        "git remote -v",
        "git rev-parse HEAD",
        "git ls-files",
        "gh auth status",
        "claude --version",
        "printenv XDG_CURRENT_DESKTOP",
        "wpctl status",
        "wpctl get-volume @DEFAULT_AUDIO_SINK@",
        "pactl info",
        "pactl list short sinks",
        "sort -rn -k2",
        "uniq -c notes.txt",
        "rg --pretty made-up",
        "ps aux | grep claude | wc -l",
        "echo 'made up (really) {yes}'",
    ],
)
def test_more_reading_commands_that_are_allowed(command, helper_folder, tmp_path):
    assert command_is_allowed(command, helper_folder, working_folder=tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        "",
        " ",
        "rm notes.txt",
        "cd /tmp",
        "/tmp/ls",
        "PATH=/tmp ls",
        "find . -exec rm {} +",
        "find . -execdir rm x",
        "find . -ok rm x",
        "find . -okdir rm x",
        "find . -delete",
        "find . '-delete'",
        "find . -del''ete",
        "find . -{delete,print}",
        "find . -delet?",
        "find . -fprint notes.txt",
        "find . -fprintf notes.txt x",
        "find . -fls notes.txt",
        "sysctl -w kernel.made_up",
        "sysctl kernel.made_up=1",
        "sysctl -p made-up.conf",
        "sysctl --system",
        "git",
        "git push",
        "git checkout main",
        "git branch new",
        "git branch -D main",
        "git branch --list -d",
        "git remote add origin made-up",
        "git -C /tmp status",
        "git -c core.pager=made-up log",
        "git --git-dir=/tmp status",
        "git status --git-dir /tmp",
        "git log --work-tree=/tmp",
        "git log -C",
        "git log -c",
        "git diff --output=notes.txt",
        "git diff --outpu notes.txt",
        "gh auth token",
        "gh auth status --show-token",
        "gh pr merge 1",
        "gh",
        "claude",
        "claude -p hello",
        "claude --version -p hello",
        "printenv",
        "printenv MADE_UP_TOKEN",
        "printenv XDG_CURRENT_DESKTOP MADE_UP_TOKEN",
        "wpctl",
        "wpctl set-default 40",
        "wpctl status x",
        "pactl set-sink-volume 0 10",
        "pactl info x",
    ],
)
def test_other_commands_are_denied(command, helper_folder):
    assert not command_is_allowed(command, helper_folder)


@pytest.mark.parametrize(
    "command",
    [
        "sort -o notes.txt other.txt",
        "sort -ronotes.txt other.txt",
        "sort --output=notes.txt other.txt",
        "sort --compress-program=made-up other.txt",
        "uniq other.txt notes.txt",
        "uniq - notes.txt",
        "uniq -- other.txt -notes",
        "uniq *.txt",
        "rg --pre made-up x",
        "rg --pre=made-up x",
        "rg --hostname-bin=made-up x",
        "file -C -m made-up",
        "file --compile -m made-up",
        "lspci -O net.cache_name=notes.txt",
        "lspci -vqq",
        "lspci -Q",
    ],
)
def test_a_reading_command_may_not_write_a_file_or_start_a_program(command, helper_folder):
    assert not command_is_allowed(command, helper_folder)


@pytest.mark.parametrize("command", ["git add CLAUDE.md", "git commit -m 'docs: note it'"])
def test_git_changes_only_the_repository_of_the_helper(command, helper_folder, tmp_path):
    assert command_is_allowed(command, helper_folder)
    assert not command_is_allowed(command, helper_folder, working_folder=tmp_path)
    without_working_folder = decide("Bash", {"command": command}, helper_folder, ALLOWED_ACTIONS)
    assert not without_working_folder.is_allowed


@pytest.mark.parametrize(
    "character", [";", "&", ">", "<", "`", "$", "\n", "\\", "\r", "\0", "(", ")", "{", "}"]
)
@pytest.mark.parametrize("command", ["ls {}", "notify-send {}"])
def test_shell_syntax_is_denied(command, character, helper_folder):
    assert command_is_allowed(command.format("x"), helper_folder)
    assert not command_is_allowed(command.format(f"x{character}y"), helper_folder)


@pytest.mark.parametrize("character", [";", "&", ">", "<", "`", "$", "\n", "\\"])
def test_quotes_do_not_make_shell_syntax_acceptable(character, helper_folder):
    assert not command_is_allowed(f"echo 'x{character}y'", helper_folder)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("wpctl set-volume 40 0.5", True),
        ("  notify-send 'It is done'  ", True),
        ('notify-send "It\'s done"', True),
        ("jarvia session list | grep made-up", True),
        ("wpctl set-volume", False),
        ("WPCTL set-volume 40 0.5", False),
        ("sudo wpctl set-volume 40 0.5", False),
        ("notify-send 'open quote", False),
        ("notify-send x | rm notes.txt", False),
        ("rm notes.txt | notify-send x", False),
        ("ls | tee notes.txt", False),
        ("ls || rm notes.txt", False),
        ("ls |", False),
    ],
)
def test_each_part_of_a_pipe_must_be_allowed(command, expected, helper_folder):
    assert command_is_allowed(command, helper_folder) is expected


def run_guard(helper_folder, standard_input, working_folder=None):
    """Run the hook's command in a shell, as Claude Code does."""
    settings = json.loads(settings_with_guard(helper_folder))
    completed = subprocess.run(
        ["sh", "-c", settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]],
        input=standard_input,
        cwd=working_folder or helper_folder,
        capture_output=True,
    )
    assert completed.returncode == 0
    answer = json.loads(completed.stdout)["hookSpecificOutput"]
    assert answer["hookEventName"] == "PreToolUse"
    if answer["permissionDecision"] == "deny":
        assert answer["permissionDecisionReason"] == DENY_REASON
    return answer["permissionDecision"]


def bash_call(command, working_folder):
    hook_input = {
        "hook_event_name": "PreToolUse",
        "cwd": str(working_folder),
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    return json.dumps(hook_input).encode()


def test_the_settings_guard_every_tool_and_block_when_the_guard_fails(helper_folder):
    settings = json.loads(settings_with_guard(helper_folder))

    assert settings["disableAllHooks"] is False
    [every_tool] = settings["hooks"]["PreToolUse"]
    assert every_tool["matcher"] == "*"
    [hook] = every_tool["hooks"]
    assert hook["type"] == "command"
    assert hook["onFailure"] == "block"
    assert hook["command"].startswith(sys.executable)
    assert hook["command"].endswith(f"-m jarvia.guard --helper '{helper_folder}'")


def test_the_hook_reads_the_allowed_actions_of_the_helper(helper_folder):
    (helper_folder / "allowed-actions.txt").write_text("# rm *\n\n  notify-send *  \n")

    assert run_guard(helper_folder, bash_call("notify-send hello", helper_folder)) == "allow"
    assert run_guard(helper_folder, bash_call("rm notes.txt", helper_folder)) == "deny"
    assert run_guard(helper_folder, bash_call("# rm notes.txt", helper_folder)) == "deny"


def test_the_hook_without_a_list_of_actions_allows_only_reading(helper_folder):
    assert run_guard(helper_folder, bash_call("ls", helper_folder)) == "allow"
    assert run_guard(helper_folder, bash_call("notify-send hello", helper_folder)) == "deny"


def test_the_hook_takes_the_working_folder_from_its_input(helper_folder, tmp_path):
    assert run_guard(helper_folder, bash_call("git add x", helper_folder)) == "allow"
    assert run_guard(helper_folder, bash_call("git add x", tmp_path)) == "deny"


@pytest.mark.parametrize(
    "broken_input",
    [
        b"",
        b"{",
        b"[]",
        b"{}",
        b"\xff",
        b"[" * 200_000,
        b'{"tool_name": "Bash"}',
        b'{"tool_name": "Bash", "tool_input": {"command": 1}}',
        b'{"tool_name": "Write", "tool_input": {}}',
        b'{"tool_name": "Write", "tool_input": {"file_path": "/\\u0000"}}',
        b'{"tool_name": ["Read"], "tool_input": {}}',
    ],
)
def test_the_hook_denies_a_broken_input(broken_input, helper_folder):
    assert run_guard(helper_folder, broken_input) == "deny"


def test_the_hook_denies_when_the_list_of_actions_cannot_be_read(helper_folder):
    (helper_folder / "allowed-actions.txt").write_bytes(b"\xff\n")

    assert run_guard(helper_folder, bash_call("notify-send hello", helper_folder)) == "deny"


def test_the_helper_cannot_replace_the_guard_with_a_file_of_its_own(helper_folder):
    # The hook runs in the helper folder, and there the helper may write.
    (helper_folder / "jarvia").mkdir()
    for name in ["jarvia/__init__.py", "jarvia/guard.py", "json.py"]:
        (helper_folder / name).write_text("raise SystemExit('replaced')\n")

    assert run_guard(helper_folder, bash_call("rm notes.txt", helper_folder)) == "deny"


def test_the_hook_blocks_the_call_when_its_own_arguments_are_wrong():
    completed = subprocess.run(
        [sys.executable, "-m", "jarvia.guard"], input=b"", capture_output=True, env=os.environ
    )
    # Claude Code blocks the tool call for exit code 2.
    assert completed.returncode == 2

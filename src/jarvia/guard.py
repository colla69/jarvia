"""Decides what the helper session may do on the owner's machine.

Claude Code runs this module as a hook before each tool call. The input and the output are
described at https://code.claude.com/docs/en/hooks. When in doubt, the guard denies.
"""

import argparse
import json
import re
import shlex
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

ALLOWED_ACTIONS_NAME = "allowed-actions.txt"
SESSIONS_FOLDER_NAME = "sessions"

DENY_REASON = (
    "This helper may not do that. Tell the owner in one sentence what you wanted to do. "
    f"The owner can allow it with a line in {ALLOWED_ACTIONS_NAME} in the helper folder."
)

_ALLOWED_TOOLS = frozenset(
    ["Read", "Glob", "Grep", "Skill", "ListAgents", "SendMessage", "Agent", "Task", "TodoWrite"]
)
_PATH_KEY_BY_WRITING_TOOL = {
    "Edit": "file_path",
    "Write": "file_path",
    "NotebookEdit": "notebook_path",
}
# These can hold commands that Claude Code or git would run without asking the guard.
# With a file `HEAD`, git takes a folder for a repository and starts what its `config` names.
_PROTECTED_NAMES = frozenset({".claude", ".git", ".mcp.json", "head"})
# Only the owner names the allowed actions. The pid files under `sessions` decide which
# process `jarvia session stop` ends.
_NAMES_THE_HELPER_MAY_NOT_WRITE = frozenset({ALLOWED_ACTIONS_NAME, SESSIONS_FOLDER_NAME})

_REFUSED_CHARACTERS = frozenset(";&><`$\n\\\r\0")
_QUOTED_TEXT = re.compile(r"'[^']*'|\"[^\"]*\"")
# Braces turn one word into several, and zsh runs commands that stand in brackets after a `*`.
_REFUSED_UNQUOTED = re.compile(r"[(){}'\"]")
_FILE_NAME_PATTERN = re.compile(r"[*?\[]")

_HARMLESS_COMMANDS = frozenset(
    [
        "ls",
        "cat",
        "head",
        "tail",
        "wc",
        "grep",
        "cut",
        "tr",
        "stat",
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
        "lsusb",
        "sw_vers",
        "system_profiler",
    ]
)
# The words with which a reading command would write a file or start a program. Many commands
# also accept the beginning of a long option, and several short options in one word.
_REFUSED_WORD_BY_COMMAND = {
    "find": re.compile(r"-(exec|ok|delete|fprint|fls).*", re.DOTALL),
    "sort": re.compile(r"-(?!-).*o.*|--(o|co).*", re.DOTALL),
    "rg": re.compile(r"--pre(=.*)?|--hostname-bin.*", re.DOTALL),
    "file": re.compile(r"-(?!-).*C.*|--c.*", re.DOTALL),
    # -q and -Q write a cache file, and -O can name any file as that cache.
    "lspci": re.compile(r"-(?!-).*[OqQ].*", re.DOTALL),
    "sysctl": re.compile(r"-(?!-).*[wpf].*|--[lsw].*|.*=.*", re.DOTALL),
    "git": re.compile(r"-C|-c|--(git-dir|work-tree|ou).*", re.DOTALL),
}
_READING_GIT_SUBCOMMANDS = frozenset({"status", "log", "diff", "show", "rev-parse", "ls-files"})
_LISTING_GIT_SUBCOMMANDS = frozenset({"branch", "remote"})
_LISTING_GIT_OPTIONS = frozenset({"-v", "-a", "--list"})
_COMMITTING_GIT_SUBCOMMANDS = frozenset({"add", "commit"})
_EXACT_COMMANDS = frozenset(
    {
        ("gh", "auth", "status"),
        ("claude", "--version"),
        # Only this variable: others can hold a password or a token.
        ("printenv", "XDG_CURRENT_DESKTOP"),
        ("wpctl", "status"),
        ("pactl", "info"),
    }
)
_COMMAND_BEGINNINGS = frozenset({("wpctl", "get-volume"), ("pactl", "list")})


@dataclass(frozen=True)
class Decision:
    is_allowed: bool
    reason: str


_ALLOW = Decision(True, "The guard of Jarvia allows this.")
_DENY = Decision(False, DENY_REASON)


def settings_with_guard(helper_folder: Path) -> str:
    """The value for `claude --settings` that runs this guard before each tool call."""
    # -P: the hook runs in the helper folder, where the helper may write. Without it, Python
    # would load a `jarvia/guard.py` from there instead of this file.
    command = [sys.executable, "-P", "-m", "jarvia.guard", "--helper", str(helper_folder)]
    hook = {
        "type": "command",
        "command": shlex.join(command),
        # By default, Claude Code goes on with the tool call when a hook crashes.
        "onFailure": "block",
    }
    return json.dumps(
        {
            # The owner's own settings may switch all hooks off, and this one must run.
            "disableAllHooks": False,
            "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [hook]}]},
        }
    )


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m jarvia.guard")
    parser.add_argument("--helper", type=Path, required=True, metavar="FOLDER")
    helper_folder = parser.parse_args().helper
    try:
        decision = _decide_hook_input(sys.stdin.buffer.read(), helper_folder)
    except Exception:
        # Whatever went wrong, the guard must not fail open.
        decision = _DENY
    print(json.dumps(_hook_answer(decision)))
    return 0


def _decide_hook_input(hook_input: bytes, helper_folder: Path) -> Decision:
    tool_call = json.loads(hook_input)
    working_folder = tool_call.get("cwd")
    return decide(
        tool_call["tool_name"],
        tool_call["tool_input"],
        helper_folder,
        _read_allowed_actions(helper_folder),
        None if working_folder is None else Path(working_folder),
    )


def _read_allowed_actions(helper_folder: Path) -> tuple[str, ...]:
    try:
        text = (helper_folder / ALLOWED_ACTIONS_NAME).read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    lines = [line.strip() for line in text.splitlines()]
    return tuple(line for line in lines if line and not line.startswith("#"))


def _hook_answer(decision: Decision) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow" if decision.is_allowed else "deny",
            "permissionDecisionReason": decision.reason,
        }
    }


def decide(
    tool_name: str,
    tool_input: dict,
    helper_folder: Path,
    allowed_actions: Sequence[str],
    working_folder: Path | None = None,
) -> Decision:
    """Decide about one tool call.

    `allowed_actions` holds the patterns of the owner. `working_folder` is where a command would
    run; without it, no command counts as one inside the helper folder.
    """
    if tool_name in _ALLOWED_TOOLS:
        is_allowed = True
    elif tool_name in _PATH_KEY_BY_WRITING_TOOL:
        path = tool_input[_PATH_KEY_BY_WRITING_TOOL[tool_name]]
        is_allowed = _may_change_file(Path(path), helper_folder)
    elif tool_name == "Bash":
        runs_in_helper_folder = (
            working_folder is not None and working_folder.resolve() == helper_folder.resolve()
        )
        is_allowed = _may_run(tool_input["command"], allowed_actions, runs_in_helper_folder)
    else:
        is_allowed = False
    return _ALLOW if is_allowed else _DENY


def _may_change_file(path: Path, helper_folder: Path) -> bool:
    if not path.is_absolute():
        return False
    real_path = path.resolve()
    real_folder = helper_folder.resolve()
    if real_path == real_folder or not real_path.is_relative_to(real_folder):
        return False
    if real_path == (real_folder / ALLOWED_ACTIONS_NAME).resolve():
        return False
    # On a Mac, `.CLAUDE` and `.claude` are the same folder.
    names = [name.casefold() for name in real_path.relative_to(real_folder).parts]
    return names[0] not in _NAMES_THE_HELPER_MAY_NOT_WRITE and _PROTECTED_NAMES.isdisjoint(names)


def _may_run(command: str, allowed_actions: Sequence[str], runs_in_helper_folder: bool) -> bool:
    if not _REFUSED_CHARACTERS.isdisjoint(command):
        return False
    if _REFUSED_UNQUOTED.search(_without_quoted_text(command)):
        return False
    return all(
        _is_allowed_action(part, allowed_actions) or _only_reads(part, runs_in_helper_folder)
        for part in map(str.strip, command.split("|"))
    )


def _without_quoted_text(command: str) -> str:
    """The command with each quoted text left out. A quote that is never closed stays."""
    return _QUOTED_TEXT.sub("", command)


def _is_allowed_action(part: str, allowed_actions: Sequence[str]) -> bool:
    return any(fnmatchcase(part, pattern) for pattern in allowed_actions)


def _only_reads(part: str, runs_in_helper_folder: bool) -> bool:
    try:
        words = shlex.split(part)
    except ValueError:
        # A quote is not closed, for example because the `|` stood inside quotes.
        return False
    if not words:
        return False
    first_word = words[0]
    if first_word in _HARMLESS_COMMANDS:
        return True
    if tuple(words) in _EXACT_COMMANDS or tuple(words[:2]) in _COMMAND_BEGINNINGS:
        return True
    # The shell would replace a pattern by file names, and a file can be named like an option.
    if _FILE_NAME_PATTERN.search(_without_quoted_text(part)):
        return False
    refused_word = _REFUSED_WORD_BY_COMMAND.get(first_word)
    if refused_word is not None and any(refused_word.fullmatch(word) for word in words[1:]):
        return False
    if first_word == "git":
        return _is_allowed_git(words[1:], runs_in_helper_folder)
    if first_word == "uniq":
        return _uniq_only_reads(words[1:])
    return refused_word is not None


def _is_allowed_git(arguments: Sequence[str], runs_in_helper_folder: bool) -> bool:
    if not arguments:
        return False
    subcommand, *further_words = arguments
    if subcommand in _LISTING_GIT_SUBCOMMANDS:
        return _LISTING_GIT_OPTIONS.issuperset(further_words)
    if subcommand in _COMMITTING_GIT_SUBCOMMANDS:
        return runs_in_helper_folder
    return subcommand in _READING_GIT_SUBCOMMANDS


def _uniq_only_reads(arguments: Sequence[str]) -> bool:
    """`uniq` writes to the second file it gets."""
    files = [word for word in arguments if word == "-" or not word.startswith("-")]
    return "--" not in arguments and len(files) <= 1


if __name__ == "__main__":
    raise SystemExit(main())

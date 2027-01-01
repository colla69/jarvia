"""Stops the helper session before it does something on the owner's never-list.

Claude Code runs this module as a hook before each tool call. The input and the output are
described at https://code.claude.com/docs/en/hooks. Everything runs unless a rule of the
never-list forbids it, but when the guard itself fails, it denies.
"""

import argparse
import json
import shlex
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from jarvia.command_rules import Rule, Rules, judge_command
from jarvia.protected_paths import ProtectedPaths, resolved_path
from jarvia.refusal_log import add_refusal

_NO_OTHER_WAY = (
    " Tell the owner in one sentence what you wanted to do and why the guard refused."
    " Do not reach the same result another way."
)
REASONS = {
    Rule.WIPES_A_WHOLE_FOLDER: "The guard refuses this: it would wipe a whole folder."
    + _NO_OTHER_WAY,
    Rule.REMOVES_AN_UNREAD_TARGET: (
        "The guard refuses this: rm -r with a variable or a substitution in its target."
        " Write the real path into the command and run it again."
    ),
    Rule.DESTROYS_A_DISK_OR_FILE: (
        "The guard refuses this: it would destroy a disk or a file for good." + _NO_OTHER_WAY
    ),
    Rule.FREEZES_THE_MACHINE: "The guard refuses this: it would freeze the machine."
    + _NO_OTHER_WAY,
    Rule.RUNS_A_DOWNLOAD: (
        "The guard refuses this: it runs a download as a program."
        " Download the file, read it, and then run it."
    ),
    Rule.TOUCHES_A_SECRET: (
        "The guard refuses this: it reads or changes a login or a token." + _NO_OTHER_WAY
    ),
    Rule.CHANGES_A_GUARD_FILE: (
        "The guard refuses this: it may change the installed Jarvia, blocked-actions.txt or"
        " the hook settings of the helper. If you only wanted to read there, use the tools"
        " Read, Grep or Glob, or commands that only read, such as grep, cat, ls and head."
        " If you wanted to change something there, tell the owner in one sentence what and"
        " why. Do not reach the change another way."
    ),
    Rule.BLOCKED_BY_THE_OWNER: (
        "The guard refuses this: blocked-actions.txt of the owner lists it." + _NO_OTHER_WAY
    ),
    Rule.UNCLEAR_COMMAND: (
        "The guard refuses this: it cannot read the command."
        " Write it more plainly and run it again."
    ),
}
FAILURE_REASON = (
    "The guard of Jarvia could not check this, so it does not run. Tell the owner in one "
    "sentence what you wanted to do. Never look for another way to do it."
)

# These only read, so they may name the guard's own files.
_READING_TOOLS = frozenset({"Read", "Grep", "Glob"})
# The keys of a tool's input that hold a path have one of these in their name. Other texts, such
# as a message or the content of a note, may mention a protected file.
_PARTS_OF_PATH_KEYS = ("path", "file", "folder", "directory", "glob", "uri")

# Gets the rule and the text of a refused action.
RefusalLog = Callable[[Rule, str], None]


@dataclass(frozen=True)
class Decision:
    is_allowed: bool
    reason: str


_ALLOW = Decision(True, "The guard of Jarvia allows this.")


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
        decision = Decision(False, FAILURE_REASON)
    print(json.dumps(_hook_answer(decision)))
    return 0


def _decide_hook_input(hook_input: bytes, helper_folder: Path) -> Decision:
    if not helper_folder.is_dir():
        raise FileNotFoundError(helper_folder)
    tool_call = json.loads(hook_input)
    working_folder = tool_call.get("cwd")
    return decide(
        tool_call["tool_name"],
        tool_call["tool_input"],
        Rules.read(ProtectedPaths(helper_folder)),
        None if working_folder is None else Path(working_folder),
        lambda rule, action_text: add_refusal(helper_folder, rule.value, action_text),
    )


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
    rules: Rules,
    working_folder: Path | None,
    log_refusal: RefusalLog,
) -> Decision:
    """Allow a tool call, or log it and deny it with the reason of its rule."""
    rule = judge(tool_name, tool_input, rules, working_folder)
    if rule is None:
        return _ALLOW
    log_refusal(rule, _action_text(tool_input))
    return Decision(False, REASONS[rule])


def judge(
    tool_name: str, tool_input: dict, rules: Rules, working_folder: Path | None
) -> Rule | None:
    """Return the rule of the never-list that a tool call breaks, or None if it runs.

    `working_folder` is where the call would run. None means that nobody knows.
    """
    if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
        raise TypeError("a tool call has a name and an input")
    if tool_name == "Bash" or isinstance(tool_input.get("command"), str):
        rule = judge_command(tool_input["command"], rules, working_folder)
        if rule is not None:
            return rule
    for path_text in _named_paths(tool_name, tool_input):
        rule = _judge_named_path(tool_name, path_text, rules.paths, working_folder)
        if rule is not None:
            return rule
    return None


def _named_paths(tool_name: str, tool_input: dict) -> Iterator[str]:
    for key, setting in tool_input.items():
        is_path = any(part in key.casefold() for part in _PARTS_OF_PATH_KEYS)
        if tool_name == "Glob" and key == "pattern":
            is_path = True
        if isinstance(setting, dict):
            yield from _named_paths(tool_name, setting)
        elif is_path:
            texts = setting if isinstance(setting, list) else [setting]
            yield from (text for text in texts if isinstance(text, str))


def _judge_named_path(
    tool_name: str, path_text: str, paths: ProtectedPaths, folder: Path | None
) -> Rule | None:
    # With its links followed, an innocent name can lead to a secret or to a guard file.
    real_path = resolved_path(path_text, folder)
    real_text = "" if real_path is None else str(real_path)
    if (
        paths.names_a_secret(path_text)
        or paths.may_match_a_secret(path_text)
        or paths.names_a_secret(real_text)
    ):
        return Rule.TOUCHES_A_SECRET
    if tool_name in _READING_TOOLS:
        return None
    if (
        paths.names_a_guard_file(path_text, folder)
        or paths.may_match_a_guard_file(path_text, folder)
        or (real_text and paths.names_a_guard_file(real_text, None))
    ):
        return Rule.CHANGES_A_GUARD_FILE
    return None


def _action_text(tool_input: dict) -> str:
    for key in ("command", "file_path", "notebook_path", "path", "pattern"):
        if isinstance(tool_input.get(key), str):
            return tool_input[key]
    return ""


if __name__ == "__main__":
    raise SystemExit(main())

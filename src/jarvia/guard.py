"""Stops the helper session before it does something dangerous on the owner's machine.

Claude Code runs this module as a hook before each tool call. The input and the output are
described at https://code.claude.com/docs/en/hooks. Everything runs unless it is dangerous, but
when the guard itself fails, it denies.
"""

import argparse
import json
import shlex
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from jarvia.command_rules import Answer, Rules, judge_command
from jarvia.config import default_config_path
from jarvia.confirmation import Confirmations
from jarvia.protected_paths import ProtectedPaths, names_action_file, resolved_path

CONFIRM_REASON = (
    "This needs a yes from the owner. Say in one sentence exactly what you will do, and ask "
    "for a yes. After the yes, make the same call again, unchanged."
)
NEVER_REASON = (
    "This is never allowed by voice. Tell the owner in one sentence what you wanted to do. "
    "Never look for another way to do it."
)
FAILURE_REASON = (
    "The guard of Jarvia could not check this, so it does not run. Tell the owner in one "
    "sentence what you wanted to do. Never look for another way to do it."
)

_WRITING_TOOLS = frozenset({"Edit", "Write", "NotebookEdit"})
# The keys of a tool's input that hold a path have one of these in their name. Other texts, such
# as a message or the content of a note, may mention a protected file.
_PARTS_OF_PATH_KEYS = ("path", "file", "folder", "directory", "glob", "uri")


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
        Rules.read(ProtectedPaths(helper_folder, default_config_path())),
        None if working_folder is None else Path(working_folder),
        Confirmations(helper_folder),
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
    confirmations: Confirmations,
) -> Decision:
    """Judge one tool call, and for a call that needs a yes, look whether the owner said it."""
    answer = judge(tool_name, tool_input, rules, working_folder)
    if answer is Answer.FREE:
        return _ALLOW
    action_text = _action_text(tool_input)
    if answer is Answer.NEVER:
        confirmations.log("never", tool_name, action_text)
        return Decision(False, NEVER_REASON)
    # The same command does something else in another folder, so the folder belongs to it.
    action = {"tool": tool_name, "input": tool_input, "folder": str(working_folder)}
    if confirmations.has_yes_for(action):
        confirmations.use_up_yes()
        confirmations.log("confirmed", tool_name, action_text)
        return _ALLOW
    confirmations.wait_for_yes(action)
    confirmations.log("confirm", tool_name, action_text)
    return Decision(False, CONFIRM_REASON)


def judge(tool_name: str, tool_input: dict, rules: Rules, working_folder: Path | None) -> Answer:
    """Say whether a tool call may run, without a look at what the owner said.

    `working_folder` is where the call would run. None means that nobody knows.
    """
    if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
        raise TypeError("a tool call has a name and an input")
    if tool_name == "Bash" or isinstance(tool_input.get("command"), str):
        answer = judge_command(tool_input["command"], rules, working_folder)
        if answer is Answer.NEVER:
            return answer
    else:
        answer = Answer.FREE
    named_paths = list(_named_paths(tool_name, tool_input))
    if any(_is_protected(tool_name, path, rules.paths, working_folder) for path in named_paths):
        return Answer.NEVER
    if tool_name in _WRITING_TOOLS:
        path_text = tool_input["notebook_path" if tool_name == "NotebookEdit" else "file_path"]
        path = resolved_path(path_text, working_folder)
        if not rules.paths.is_in_helper_folder(path):
            return Answer.CONFIRM
    return answer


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


def _is_protected(
    tool_name: str, path_text: str, paths: ProtectedPaths, folder: Path | None
) -> bool:
    if tool_name == "Read" and names_action_file(path_text):
        return paths.is_named_beside_action_files(path_text, folder)
    if paths.is_named_in(path_text, folder) or paths.may_be_matched_by(path_text, folder):
        return True
    path = resolved_path(path_text, folder)
    return path is not None and paths.holds(path)


def _action_text(tool_input: dict) -> str:
    for key in ("command", "file_path", "notebook_path", "path", "pattern"):
        if isinstance(tool_input.get(key), str):
            return tool_input[key]
    return ""


if __name__ == "__main__":
    raise SystemExit(main())

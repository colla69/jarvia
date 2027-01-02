"""Judges a shell command: may it run, or which rule of the never-list does it break?

This is a net against mistakes, not a wall: a program that the helper writes and starts can do
things that nobody sees in the command.
"""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from fnmatch import fnmatchcase
from pathlib import Path

from jarvia.helper import BLOCKED_ACTIONS_NAME
from jarvia.protected_paths import ProtectedPaths, resolved_path
from jarvia.shell_commands import ShellPart, UnclearCommand, split_command


class Rule(Enum):
    """A rule of the never-list. The value names it in the log of refusals."""

    WIPES_A_WHOLE_FOLDER = "wipes-a-whole-folder"
    REMOVES_AN_UNREAD_TARGET = "rm-with-a-variable"
    DESTROYS_A_DISK_OR_FILE = "destroys-a-disk-or-file"
    FREEZES_THE_MACHINE = "freezes-the-machine"
    RUNS_A_DOWNLOAD = "runs-a-download"
    TOUCHES_A_SECRET = "login-or-token"
    CHANGES_A_GUARD_FILE = "changes-a-guard-file"
    BLOCKED_BY_THE_OWNER = "blocked-by-the-owner"
    UNCLEAR_COMMAND = "unclear-command"


@dataclass(frozen=True)
class Rules:
    """What counts for one helper folder."""

    paths: ProtectedPaths
    blocked_actions: tuple[str, ...] = ()

    @classmethod
    def read(cls, paths: ProtectedPaths) -> "Rules":
        return cls(paths, _read_patterns(paths.helper_folder / BLOCKED_ACTIONS_NAME))


def _read_patterns(path: Path) -> tuple[str, ...]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ()
    lines = [line.strip() for line in text.splitlines()]
    return tuple(
        line
        for line in lines
        if line and not line.startswith("#") and line.isprintable() and "�" not in line
    )


# The commands that a check gets have lost their quotes, their variables in front and the
# folder of the program: `X=1 /bin/rm "a b"` arrives as ["rm", "a b"].
Words = Sequence[str]

_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish"})
_COMMANDS_THAT_TAKE_A_COMMAND_AS_TEXT = _SHELLS | {"su", "eval", "watch"}
_COMMANDS_THAT_START_ANOTHER = frozenset(
    ["sudo", "doas", "pkexec", "builtin", "command", "env", "exec", "ionice", "nice", "nohup"]
    + ["setsid", "stdbuf", "time", "timeout", "watch", "xargs"]
)
_FIND_OPTIONS_THAT_START_A_COMMAND = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
_FIND_OPTIONS_THAT_CHANGE = _FIND_OPTIONS_THAT_START_A_COMMAND | {"-delete"}
_SHELL_KEYWORDS = frozenset({"if", "then", "elif", "else", "do", "while", "until", "!", "{", "}"})
_COMMANDS_THAT_CHANGE_FOLDER = frozenset({"cd", "pushd", "popd"})
_DOWNLOADERS = frozenset({"curl", "wget"})
# These only read or list files, so they may name the guard's own files.
_READING_COMMANDS = (
    frozenset(
        ["cat", "head", "tail", "du", "echo", "file", "for", "grep", "ls", "stat", "wc"]
        + ["rg", "diff", "tree"]
        + ["basename", "cmp", "column", "cut", "dirname", "false", "fold", "jq", "md5sum"]
        + ["nl", "printf", "pwd", "readlink", "realpath", "rev", "sha256sum", "tac", "tr"]
        + ["true", "type", "which"]
    )
    | _COMMANDS_THAT_CHANGE_FOLDER
)
_READING_GIT_COMMANDS = frozenset(
    ["log", "show", "diff", "status", "blame", "grep", "ls-files", "rev-parse", "describe"]
)
_GIT_OPTIONS_WITH_A_VALUE = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
# These remove or move what they name. A folder that holds a guard file must stay.
_COMMANDS_THAT_REMOVE_OR_MOVE = frozenset(
    ["rm", "rmdir", "mv", "unlink", "trash", "trash-put", "gio", "rsync"]
)

# For these, the word `install` alone names a file. In `pip install x`, it does not.
_COMMANDS_THAT_TAKE_FILES = frozenset(
    ["cat", "cd", "chgrp", "chmod", "chown", "cp", "du", "file", "find", "gio", "head", "ln"]
    + ["ls", "mkdir", "mv", "pushd", "rm", "rmdir", "rsync", "stat", "tail", "tar", "tee"]
    + ["touch", "trash", "trash-put", "tree", "truncate", "unlink", "wc"]
)

_ASSIGNMENT = re.compile(r"\w+\+?=.*", re.DOTALL)
_PYTHON = re.compile(r"python[\d.]*")
_VERSIONED_PIP = re.compile(r"pip[\d.]+")
_SUBSTITUTION = re.compile(r"\$\((?P<inside>.*?)\)|`(?P<between>[^`]*)`", re.DOTALL)
_FORK_BOMB = re.compile(r"([^\s(){}|;&]+)\s*\(\)\s*\{\s*\1\s*\|\s*\1\s*&")


def judge_command(command: str, rules: Rules, folder: Path | None) -> Rule | None:
    """Return the first rule of the never-list that the command breaks, or None if it runs.

    `folder` is where the command starts. None means that nobody knows.
    """
    if _FORK_BOMB.search(command):
        return Rule.FREEZES_THE_MACHINE
    # The command inside `$(...)` runs too, so it is judged like any other.
    for substitution in _SUBSTITUTION.finditer(command):
        inner_command = substitution["inside"] or substitution["between"] or ""
        if (rule := judge_command(inner_command, rules, folder)) is not None:
            return rule
    try:
        parts = split_command(command)
    except UnclearCommand:
        return Rule.UNCLEAR_COMMAND
    if _runs_a_download(parts):
        return Rule.RUNS_A_DOWNLOAD
    if _may_enter_the_installed_copy_unseen(parts, rules.paths, folder):
        return Rule.CHANGES_A_GUARD_FILE
    # A part must pass in every folder where it may run.
    for possible_folder in _possible_folders_of_the_parts(parts, folder) or [None]:
        if (rule := _judge_parts(parts, rules, possible_folder)) is not None:
            return rule
    return None


def _judge_parts(parts: Sequence[ShellPart], rules: Rules, folder: Path | None) -> Rule | None:
    if (rule := _judge_here_documents(parts, rules, folder)) is not None:
        return rule
    return next(
        (rule for part in parts if (rule := _judge_part(part, rules, folder)) is not None), None
    )


def _judge_here_documents(
    parts: Sequence[ShellPart], rules: Rules, folder: Path | None
) -> Rule | None:
    """Judge the lines after `<<EOF` if a program runs them. Elsewhere they are only text."""
    texts = [text for part in parts for text in part.here_documents]
    programs = {words[0] for part in parts for words in _started_commands(part.words)}
    if not _SHELLS.isdisjoint(programs):
        for text in texts:
            if (rule := judge_command(text, rules, folder)) is not None:
                return rule
    if any(map(_PYTHON.fullmatch, programs)):
        if any(rules.paths.names_a_secret(text) for text in texts):
            return Rule.TOUCHES_A_SECRET
        if any(rules.paths.names_a_guard_file(text, folder) for text in texts):
            return Rule.CHANGES_A_GUARD_FILE
    return None


def _runs_a_download(parts: Sequence[ShellPart]) -> bool:
    is_downloading = False
    for part in parts:
        if part.separator not in {"|", "|&", "(", ")"}:
            is_downloading = False
        programs = {words[0] for words in _started_commands(part.words)}
        if is_downloading and any(
            program in _SHELLS or program == "sudo" or _PYTHON.fullmatch(program)
            for program in programs
        ):
            return True
        is_downloading = is_downloading or not _DOWNLOADERS.isdisjoint(programs)
    return False


def _may_enter_the_installed_copy_unseen(
    parts: Sequence[ShellPart], paths: ProtectedPaths, folder: Path | None
) -> bool:
    """A `cd` into `install/` that the guard cannot follow, with more commands after it."""
    if len(parts) < 2 or _possible_folders_of_the_parts(parts, folder) is not None:
        return False
    return any(
        part.words[:1]
        and part.words[0] in _COMMANDS_THAT_CHANGE_FOLDER
        and any(
            paths.is_install_folder(word, folder) or paths.names_a_guard_file(word, folder)
            for word in part.words[1:]
        )
        for part in parts
    )


def _possible_folders_of_the_parts(
    parts: Sequence[ShellPart], folder: Path | None
) -> list[Path | None] | None:
    """The folders in which the parts may run, or None if a `cd` makes that unclear."""
    changes = [part for part in parts if not _COMMANDS_THAT_CHANGE_FOLDER.isdisjoint(part.words)]
    if not changes:
        return [folder]
    first_part = parts[0]
    starts_with_one_cd = (
        changes == [first_part]
        and first_part.words[0] == "cd"
        and len(first_part.words) == 2
        and len(parts) > 1
        and parts[1].separator == "&&"
    )
    if not starts_with_one_cd:
        return None
    new_folder = resolved_path(first_part.words[1], folder)
    separators = {part.separator for part in parts}
    # Nothing runs when the `cd` fails, so every part runs in the new folder.
    if separators <= {"", "&&", "|"}:
        return [new_folder]
    # A part after `;` or `||` also runs when the `cd` failed, then in the starting folder.
    if separators <= {"", "&&", "|", ";", "||"}:
        return [new_folder, folder]
    return None


def _judge_part(part: ShellPart, rules: Rules, folder: Path | None) -> Rule | None:
    commands = list(_started_commands(part.words))
    if _is_blocked(part, commands, rules.blocked_actions):
        return Rule.BLOCKED_BY_THE_OWNER
    for words in commands:
        for is_refused, rule in _NEVER_CHECKS:
            if is_refused(words, folder):
                return rule
        if _removes_an_unread_target(words, part.replaced_words):
            return Rule.REMOVES_AN_UNREAD_TARGET
    if _names_a_secret(part, commands, rules.paths):
        return Rule.TOUCHES_A_SECRET
    if _may_change_a_guard_file(part, commands, rules.paths, folder):
        return Rule.CHANGES_A_GUARD_FILE
    for text in _commands_in_words(commands):
        if (rule := judge_command(text, rules, folder)) is not None:
            return rule
    return None


def _started_commands(words: Words) -> Iterator[Words]:
    """The command itself, and those that it may start, such as `rm x` in `sudo -n rm x`."""
    words = _without_beginning(words)
    if not words:
        return
    yield words
    if words[0] == "command" and words[1:2] in (["-v"], ["-V"]):
        return
    for index in _starts_of_other_commands(words):
        yield from _started_commands(words[index:])


def _without_beginning(words: Words) -> Words:
    index = 0
    while index < len(words) and (
        words[index] in _SHELL_KEYWORDS or _ASSIGNMENT.fullmatch(words[index])
    ):
        index += 1
    if index == len(words):
        return []
    program = words[index].rsplit("/", 1)[-1]
    if _VERSIONED_PIP.fullmatch(program):
        program = "pip"
    return [program, *words[index + 1 :]]


def _starts_of_other_commands(words: Words) -> Iterator[int]:
    if words[0] in _COMMANDS_THAT_START_ANOTHER:
        yield from _possible_starts_after_the_options(words)
    elif words[0] == "find":
        for index, word in enumerate(words):
            if word in _FIND_OPTIONS_THAT_START_A_COMMAND:
                yield index + 1
    elif _PYTHON.fullmatch(words[0]) and "-m" in words:
        yield words.index("-m") + 1


def _possible_starts_after_the_options(words: Words) -> Iterator[int]:
    """Nobody knows which options take a value, so a word after an option is only maybe a command.

    A number, such as the one after `timeout`, is no command either.
    """
    for index in range(1, len(words)):
        if words[index].startswith("-"):
            continue
        yield index
        if not words[index - 1].startswith("-") and not words[index][:1].isdigit():
            return


def _commands_in_words(commands: Sequence[Words]) -> Iterator[str]:
    """The words that hold a whole command, such as the one after `bash -c`."""
    for program, *arguments in commands:
        if program in _COMMANDS_THAT_TAKE_A_COMMAND_AS_TEXT:
            yield from (word for word in arguments if not word.startswith("-"))
        if program in {"eval", "watch"}:
            yield " ".join(arguments)
        if _types_into_a_terminal(program, arguments):
            yield " ".join(word for word in arguments[2:] if word not in {"--terminal", "--"})


def _types_into_a_terminal(program: str, arguments: Words) -> bool:
    """`jarvia screen type --terminal "ls"` writes `ls` into a terminal, where Enter runs it."""
    return program == "jarvia" and arguments[:2] == ["screen", "type"] and "--terminal" in arguments


def _is_blocked(part: ShellPart, commands: Sequence[Words], blocked_actions: Words) -> bool:
    texts = [part.text, *(" ".join(words) for words in commands)]
    return any(fnmatchcase(text, pattern) for text in texts for pattern in blocked_actions)


def _names_a_secret(part: ShellPart, commands: Sequence[Words], paths: ProtectedPaths) -> bool:
    # `du -sh ~/.*` names hidden files, but it never shows what is in them.
    shows_only_names = len(commands) == 1 and commands[0][0] in {"du", "ls", "stat"}
    targets = [target for _, target in part.redirections]
    replaced_words = targets if shows_only_names else part.replaced_words
    return any(map(paths.names_a_secret, part.all_words())) or any(
        map(paths.may_match_a_secret, replaced_words)
    )


def _may_change_a_guard_file(
    part: ShellPart, commands: Sequence[Words], paths: ProtectedPaths, folder: Path | None
) -> bool:
    """Reading a guard file runs. Everything else that names one never does."""
    if any(paths.names_a_guard_file(target, folder) for target in part.written_files()):
        return True
    if any(_removes_or_moves_a_folder_of_guard_files(words, paths, folder) for words in commands):
        return True
    only_reads = len(commands) == 1 and _only_reads(commands[0], part.replaced_words)
    if only_reads:
        return False
    is_in_installed_copy = folder is not None and paths.is_in_install_folder(folder)
    return (
        is_in_installed_copy
        or any(paths.names_a_guard_file(word, folder) for word in part.all_words())
        or any(paths.may_match_a_guard_file(word, folder) for word in part.replaced_words)
        or any(paths.is_install_folder(word, folder) for word in _named_files(commands))
        or paths.may_put_a_guard_file_in_place(part.all_words(), folder)
    )


def _only_reads(words: Words, replaced_words: set[str]) -> bool:
    program = words[0]
    if program == "find":
        return _FIND_OPTIONS_THAT_CHANGE.isdisjoint(words)
    if program == "git":
        return _git_subcommand(words)[:1] in [[name] for name in _READING_GIT_COMMANDS]
    if program in {"sort", "uniq"} and not replaced_words.isdisjoint(words):
        # `{-o,x}` or `$X` may become an option or a second file only when the shell runs it.
        return False
    if program == "sort":
        return not _sort_may_write_or_start(words)
    if program == "uniq":
        # `uniq in out` writes its second file. A lone `-` is a file too: the input.
        files = [word for word in words[1:] if word == "-" or not word.startswith("-")]
        return len(files) <= 1
    return program in _READING_COMMANDS


# `-o` writes a file, `-T` writes temporary files into a folder, `--compress-program` starts one.
_SORT_SHORT_OPTIONS_THAT_WRITE = "oT"
_SORT_LONG_OPTIONS_THAT_WRITE = ("--output", "--temporary-directory", "--compress-program")


def _sort_may_write_or_start(words: Words) -> bool:
    """Also finds `-ox`, `-ro x`, `--output=x` and a shortened name, such as `--out x`."""
    for option in _options(words):
        if option.startswith("--"):
            name = option.split("=", 1)[0]
            matches = [full for full in _SORT_LONG_OPTIONS_THAT_WRITE if full.startswith(name)]
            if len(name) > 2 and matches:
                return True
        elif not set(_SORT_SHORT_OPTIONS_THAT_WRITE).isdisjoint(option):
            return True
    return False


def _git_subcommand(words: Words) -> Words:
    """The words from the subcommand on: `git -C x log -1` gives ["log", "-1"]."""
    index = 1
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in _GIT_OPTIONS_WITH_A_VALUE else 1
    return words[index:]


def _removes_or_moves_a_folder_of_guard_files(
    words: Words, paths: ProtectedPaths, folder: Path | None
) -> bool:
    if words[0] not in _COMMANDS_THAT_REMOVE_OR_MOVE:
        return False
    return any(paths.holds_a_guard_file(word, folder) for word in _arguments(words))


def _named_files(commands: Sequence[Words]) -> Iterator[str]:
    for program, *arguments in commands:
        if program in _COMMANDS_THAT_TAKE_FILES:
            yield from arguments


def _options(words: Words) -> list[str]:
    return [word for word in words[1:] if word.startswith("-")]


def _arguments(words: Words) -> list[str]:
    return [word for word in words[1:] if not word.startswith("-")]


def _has_option(words: Words, letters: str, long_name: str) -> bool:
    """Look for one of the letters, also inside `-rf`, or for the long name or its beginning."""
    return any(
        len(option) > 2 and long_name.startswith(option)
        if option.startswith("--")
        else not set(letters).isdisjoint(option)
        for option in _options(words)
    )


_FOLDERS_NOBODY_WIPES = ("/", "/home", "/Users", "/etc", "/usr", "/var", "/boot")


def _removes_recursively(words: Words) -> bool:
    return words[0] == "rm" and _has_option(words, "rR", "--recursive")


def _wipes_a_whole_folder(words: Words, folder: Path | None) -> bool:
    if not _removes_recursively(words):
        return False
    # Without following links: on some systems, `/home` is a link to another folder.
    kept_folders = {Path(name) for name in _FOLDERS_NOBODY_WIPES} | {Path.home()}
    kept_folders |= {kept_folder.resolve() for kept_folder in kept_folders}
    for target in _arguments(words):
        if target in {"*", "./*"}:
            return True
        wiped_folder = target.removesuffix("*") if target.endswith("/*") else target
        if resolved_path(wiped_folder, folder) in kept_folders:
            return True
    return False


def _removes_an_unread_target(words: Words, replaced_words: set[str]) -> bool:
    """`rm -rf $DIR`: the guard cannot see what goes. `rm -rf build/*` is written out."""
    if not _removes_recursively(words):
        return False
    return any(
        "`" in target or ("$" in target and target in replaced_words)
        for target in _arguments(words)
    )


def _destroys_a_disk_or_file(words: Words, folder: Path | None) -> bool:
    program = words[0]
    if program == "dd":
        return any(word.startswith("of=/dev/") for word in words)
    return program in {"mkfs", "shred"} or program.startswith("mkfs.")


def _shows_a_secret(words: Words, folder: Path | None) -> bool:
    program, *others = words
    if program in {"env", "printenv"}:
        # `env X=1` and `env -0` show every variable too.
        return all(word.startswith("-") or _ASSIGNMENT.fullmatch(word) for word in others)
    if program == "gh":
        shows_token = "token" in others or _has_option(words, "t", "--show-token")
        return "auth" in others and shows_token
    if program == "security":
        return any(re.fullmatch(r"find-.*-password|dump-keychain", word) for word in others)
    # `keyring` comes with Jarvia and prints any password, such as the app password of a mail.
    return program in {"secret-tool", "keyring"}


_NEVER_CHECKS: tuple[tuple[Callable[[Words, Path | None], bool], Rule], ...] = (
    (_wipes_a_whole_folder, Rule.WIPES_A_WHOLE_FOLDER),
    (_destroys_a_disk_or_file, Rule.DESTROYS_A_DISK_OR_FILE),
    (_shows_a_secret, Rule.TOUCHES_A_SECRET),
)

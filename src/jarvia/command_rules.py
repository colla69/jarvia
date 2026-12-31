"""Judges a shell command: may it run, does it need a yes, or must it never run?

This is a guard rail against mistakes, not a wall: a program that the helper writes and starts
can do things that nobody sees in the command.
"""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from enum import IntEnum
from fnmatch import fnmatchcase
from pathlib import Path

from jarvia.helper import ALLOWED_ACTIONS_NAME, BLOCKED_ACTIONS_NAME
from jarvia.protected_paths import (
    ProtectedPaths,
    may_match_owner_file,
    mentions_settings_name,
    resolved_path,
)
from jarvia.shell_commands import ShellPart, UnclearCommand, split_command


class Answer(IntEnum):
    """A higher number is stricter, so `max` finds the strictest answer."""

    FREE = 0
    CONFIRM = 1
    NEVER = 2


@dataclass(frozen=True)
class Rules:
    """What counts for one helper folder."""

    paths: ProtectedPaths
    allowed_actions: tuple[str, ...] = ()
    blocked_actions: tuple[str, ...] = ()

    @classmethod
    def read(cls, paths: ProtectedPaths) -> "Rules":
        return cls(
            paths,
            _read_patterns(paths.helper_folder / ALLOWED_ACTIONS_NAME),
            _read_patterns(paths.helper_folder / BLOCKED_ACTIONS_NAME),
        )


def _read_patterns(path: Path) -> tuple[str, ...]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ()
    lines = [line.strip() for line in text.splitlines()]
    return tuple(
        line
        for line in lines
        if line and not line.startswith("#") and line.isprintable() and "\ufffd" not in line
    )


# The commands that a check gets have lost their quotes, their variables in front and the
# folder of the program: `X=1 /bin/rm "a b"` arrives as ["rm", "a b"].
Words = Sequence[str]

_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish"})
_COMMANDS_THAT_TAKE_A_COMMAND_AS_TEXT = _SHELLS | {"su", "eval", "watch"}
_COMMANDS_BECOMING_ROOT = frozenset({"sudo", "doas", "pkexec", "su"})
_COMMANDS_THAT_START_ANOTHER = (_COMMANDS_BECOMING_ROOT - {"su"}) | {
    "builtin",
    "command",
    "env",
    "exec",
    "ionice",
    "nice",
    "nohup",
    "setsid",
    "stdbuf",
    "time",
    "timeout",
    "watch",
    "xargs",
}
_FIND_OPTIONS_THAT_START_A_COMMAND = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
_SHELL_KEYWORDS = frozenset({"if", "then", "elif", "else", "do", "while", "until", "!", "{", "}"})
_COMMANDS_THAT_CHANGE_FOLDER = frozenset({"cd", "pushd", "popd"})
_DOWNLOADERS = frozenset({"curl", "wget"})
_COMMANDS_THAT_MAY_SHOW_OWNER_FILES = frozenset({"cat", "head", "tail"})
# With a pattern such as `*.txt`, these can only read a file of the owner.
_READING_COMMANDS = _COMMANDS_THAT_MAY_SHOW_OWNER_FILES | {"du", "echo", "file", "for", "grep"}
_READING_COMMANDS |= {"ls", "stat", "wc"}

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
_HIDDEN_COMMAND = re.compile(r"\$\(|`|[<>]\(")
_FORK_BOMB = re.compile(r"([^\s(){}|;&]+)\s*\(\)\s*\{\s*\1\s*\|\s*\1\s*&")
_PROGRAM_THAT_ONLY_THE_SHELL_KNOWS = re.compile(r"[*?$]|\[.+\]|\{.*,.*\}")


def judge_command(command: str, rules: Rules, folder: Path | None) -> Answer:
    """Judge each part of the command and take the strictest answer.

    `folder` is where the command starts. None means that nobody knows.
    """
    if _FORK_BOMB.search(command):
        return Answer.NEVER
    # The guard cannot see what such a command puts into the line, whatever the owner allows.
    answer = Answer.CONFIRM if _HIDDEN_COMMAND.search(command) else Answer.FREE
    for substitution in _SUBSTITUTION.finditer(command):
        inner_command = substitution["inside"] or substitution["between"] or ""
        answer = max(answer, judge_command(inner_command, rules, folder))
    try:
        parts = split_command(command)
    except UnclearCommand:
        is_protected = rules.paths.is_named_in(command, folder)
        return Answer.NEVER if is_protected else max(answer, Answer.CONFIRM)
    if _runs_a_download(parts):
        return Answer.NEVER
    folder = _folder_of_the_parts(parts, folder)
    if folder is not None and rules.paths.is_in_install_folder(folder):
        return Answer.NEVER
    answer = max(answer, _judge_here_documents(parts, rules, folder))
    return max([answer, *(_judge_part(part, rules, folder) for part in parts)])


def _judge_here_documents(parts: Sequence[ShellPart], rules: Rules, folder: Path | None) -> Answer:
    """Judge the lines after `<<EOF` if a program runs them. Elsewhere they are only text."""
    texts = [text for part in parts for text in part.here_documents]
    programs = {words[0] for part in parts for words in _started_commands(part.words)}
    answers = [Answer.FREE]
    if not _SHELLS.isdisjoint(programs):
        answers += [judge_command(text, rules, folder) for text in texts]
    if any(map(_PYTHON.fullmatch, programs)) and any(
        rules.paths.is_named_in(text, folder) for text in texts
    ):
        answers.append(Answer.NEVER)
    return max(answers)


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


def _folder_of_the_parts(parts: Sequence[ShellPart], folder: Path | None) -> Path | None:
    """The folder in which the parts run, or None if a `cd` makes that unclear."""
    changes = [part for part in parts if not _COMMANDS_THAT_CHANGE_FOLDER.isdisjoint(part.words)]
    if not changes:
        return folder
    first_part = parts[0]
    # Only here is it certain that nothing runs in another folder, even if the `cd` fails.
    is_clear = (
        changes == [first_part]
        and first_part.words[0] == "cd"
        and len(first_part.words) == 2
        and all(part.separator in {"", "&&", "|"} for part in parts)
        and len(parts) > 1
        and parts[1].separator == "&&"
    )
    return resolved_path(first_part.words[1], folder) if is_clear else None


def _judge_part(part: ShellPart, rules: Rules, folder: Path | None) -> Answer:
    commands = list(_started_commands(part.words))
    if (
        _names_something_protected(part, commands, rules, folder)
        or _is_blocked(part, commands, rules.blocked_actions)
        or any(is_refused(words, folder) for words in commands for is_refused in _NEVER_CHECKS)
    ):
        return Answer.NEVER
    inner_answer = max(
        (judge_command(text, rules, folder) for text in _commands_in_words(commands)),
        default=Answer.FREE,
    )
    if inner_answer is Answer.NEVER:
        return Answer.NEVER
    if any(fnmatchcase(part.text, pattern) for pattern in rules.allowed_actions):
        return Answer.FREE
    if (
        _empties_a_file_elsewhere(part, rules.paths, folder)
        or _starts_an_unknown_program(part, commands)
        or _may_change_an_owner_file(part, commands, rules.paths, folder)
        or any(needs_yes(words) for words in commands for needs_yes in _CONFIRM_CHECKS)
        or any(_puts_a_file_elsewhere(words, rules.paths, folder) for words in commands)
        or any(_changes_rights_widely(words, folder) for words in commands)
    ):
        return Answer.CONFIRM
    return inner_answer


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


def _names_something_protected(
    part: ShellPart, commands: Sequence[Words], rules: Rules, folder: Path | None
) -> bool:
    paths = rules.paths
    may_show_owner_files = (
        len(part.words) > 0
        and part.words[0].rsplit("/", 1)[-1] in _COMMANDS_THAT_MAY_SHOW_OWNER_FILES
    )
    targets = [target for _, target in part.redirections]
    # `du -sh ~/.*` names hidden files, but it never shows what is in them.
    shows_only_names = len(commands) == 1 and commands[0][0] in {"du", "ls", "stat"}
    replaced_words = targets if shows_only_names else part.replaced_words
    return (
        any(paths.is_named_beside_owner_files(word, folder) for word in part.all_words())
        or any(paths.may_be_matched_by(word, folder) for word in replaced_words)
        or any(paths.names_owner_file(target, folder) for target in targets)
        or any(paths.is_install_folder(word, folder) for word in _named_files(commands, targets))
        or (not may_show_owner_files and _uses_an_owner_file(part.words, commands, paths, folder))
    )


def _named_files(commands: Sequence[Words], targets: Sequence[str]) -> Iterator[str]:
    yield from targets
    for program, *arguments in commands:
        if program in _COMMANDS_THAT_TAKE_FILES:
            yield from arguments


def _uses_an_owner_file(
    words: Words, commands: Sequence[Words], paths: ProtectedPaths, folder: Path | None
) -> bool:
    folder_of_the_words = _folder_of_git(words, folder)
    only_reads = len(commands) == 1 and commands[0][0] in _READING_COMMANDS | {"find"}
    return (
        any(paths.names_owner_file(word, folder_of_the_words) for word in words)
        or (
            not only_reads
            and paths.may_put_settings_file_in_helper_folder(words, folder_of_the_words)
        )
        or any(_downloads_a_settings_file(command, paths, folder) for command in commands)
    )


def _folder_of_git(words: Words, folder: Path | None) -> Path | None:
    """The folder after `git -C`, where git looks for its files, or else the given one."""
    if words[:2] == ["git", "-C"] and len(words) > 2 and "-C" not in words[3:]:
        return resolved_path(words[2], folder)
    return folder


def _downloads_a_settings_file(words: Words, paths: ProtectedPaths, folder: Path | None) -> bool:
    """`curl -O` and a plain `wget` name the new file like the end of the address."""
    if words[0] == "curl":
        takes_name_from_address = _has_option(words, "O", "--remote-name")
    elif words[0] == "wget":
        takes_name_from_address = not _has_option(words, "O", "--output-document")
    else:
        return False
    may_land_in_helper_folder = folder is None or folder.resolve() == paths.helper_folder.resolve()
    return (
        takes_name_from_address
        and may_land_in_helper_folder
        and any(map(mentions_settings_name, words))
    )


def _is_blocked(part: ShellPart, commands: Sequence[Words], blocked_actions: Words) -> bool:
    texts = [part.text, *(" ".join(words) for words in commands)]
    return any(fnmatchcase(text, pattern) for text in texts for pattern in blocked_actions)


def _starts_an_unknown_program(part: ShellPart, commands: Sequence[Words]) -> bool:
    """Say whether the program is a pattern or a variable, as in `$tool x`."""
    if not commands or not part.replaced_words:
        return False
    return _PROGRAM_THAT_ONLY_THE_SHELL_KNOWS.search(commands[0][0]) is not None


def _may_change_an_owner_file(
    part: ShellPart, commands: Sequence[Words], paths: ProtectedPaths, folder: Path | None
) -> bool:
    if not commands or commands[0][0] in _READING_COMMANDS:
        return False
    for word in part.replaced_words:
        parent = resolved_path(str(Path(word).parent), folder)
        is_near_owner_files = parent is None or paths.is_in_helper_folder(parent)
        if is_near_owner_files and may_match_owner_file(word):
            return True
    return False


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


def _wipes_a_whole_folder(words: Words, folder: Path | None) -> bool:
    if words[0] != "rm" or not _has_option(words, "rR", "--recursive"):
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


def _answers_for_the_owner(words: Words, folder: Path | None) -> bool:
    """A second chat records its input as words of the owner, so it could say yes."""
    return words[0] in {"jarvia", "jarvia.cli"} and "chat" in words


def _manages_mail_accounts(words: Words, folder: Path | None) -> bool:
    """Only the owner at a terminal adds or removes a mail account. Reading mail is free."""
    if words[0] not in {"jarvia", "jarvia.cli"}:
        return False
    return _arguments(words)[:2] in (["mail", "add"], ["mail", "remove"])


_NEVER_CHECKS: tuple[Callable[[Words, Path | None], bool], ...] = (
    _wipes_a_whole_folder,
    _destroys_a_disk_or_file,
    _shows_a_secret,
    _answers_for_the_owner,
    _manages_mail_accounts,
)


_PROGRAMS_THAT_NEED_A_YES = _COMMANDS_BECOMING_ROOT | {
    "rm",
    "rmdir",
    "truncate",
    "shutdown",
    "reboot",
    "poweroff",
    "halt",
    "kill",
    "pkill",
    "killall",
}


def _is_risky_program(words: Words) -> bool:
    return words[0] in _PROGRAMS_THAT_NEED_A_YES or (words[0] == "find" and "-delete" in words)


_PACMAN_OPERATION = re.compile(r"-[A-Z]\w*|--(sync|remove|upgrade|database|yay|getpkgbuild)")
_PACMAN_QUERY = re.compile(r"-Q\w*|-S[siq]*[si][siq]*|-F\w*|-[TV]")
_PACMAN_LONG_QUERIES = frozenset({"--query", "--files", "--version", "--help", "--deptest"})

_PACKAGE_MANAGERS = frozenset(
    ["apt", "apt-get", "dnf", "zypper", "brew", "pip", "pipx", "npm", "flatpak", "snap"]
)
_PACKAGE_QUERIES = frozenset(
    ["search", "se", "show", "info", "if", "list", "ls", "view", "outdated", "find", "policy"]
)
_PACKAGE_CHANGE = re.compile(
    r"add|autoremove|ci|dist-?upgrade|distro-sync|downgrade|dup|erase|full-upgrade|i|in|inject"
    r"|install|patch|purge|refresh|reinstall(-all)?|remove|rm|swap|un|uninject|uninstall(-all)?"
    r"|up|update|upgrade(-all)?|zap"
)


def _changes_packages(words: Words) -> bool:
    program = words[0]
    if program in {"pacman", "yay", "paru"}:
        operations = [word for word in words[1:] if _PACMAN_OPERATION.fullmatch(word)]
        if operations:
            return not all(map(_PACMAN_QUERY.fullmatch, operations))
        # Without any operation, `yay` and `paru` upgrade the whole system.
        return _PACMAN_LONG_QUERIES.isdisjoint(words) and "-h" not in words
    if program not in _PACKAGE_MANAGERS:
        return False
    if program == "npm" and not _is_global_npm(words):
        return False
    arguments = _arguments(words)
    if arguments and arguments[0] in _PACKAGE_QUERIES:
        return False
    return any(map(_PACKAGE_CHANGE.fullmatch, arguments))


def _is_global_npm(words: Words) -> bool:
    return not {"-g", "--global", "--location=global"}.isdisjoint(
        words
    ) or " --location global" in " ".join(words)


_READING_SERVICE_ACTIONS = re.compile(r"status|show|cat|list-.*|is-.*")


def _changes_services(words: Words) -> bool:
    arguments = _arguments(words)
    if not arguments:
        return False
    if words[0] == "systemctl":
        return _READING_SERVICE_ACTIONS.fullmatch(arguments[0]) is None
    return words[0] == "launchctl" and arguments[0] not in {"list", "print"}


_GIT_OPTIONS_WITH_A_VALUE = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})


def _publishes_or_loses_git_work(words: Words) -> bool:
    if words[0] != "git":
        return False
    index = 1
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in _GIT_OPTIONS_WITH_A_VALUE else 1
    command = words[index:]
    if not command:
        return False
    subcommand = command[0]
    if subcommand == "reset":
        return any(len(word) > 3 and "--hard".startswith(word) for word in command)
    if subcommand == "checkout":
        # `git checkout .` throws the same changes away as `git checkout -- .`.
        return not {"--", "."}.isdisjoint(command) or _has_option(command, "f", "--force")
    if subcommand == "restore":
        only_unstages = _has_option(command, "S", "--staged")
        return not only_unstages or _has_option(command, "W", "--worktree")
    if subcommand == "branch":
        is_forced = _has_option(command, "f", "--force")
        return _has_option(command, "D", "-D") or (
            is_forced and _has_option(command, "d", "--delete")
        )
    return subcommand in {"push", "clean", "rebase"}


def _uses_github(words: Words) -> bool:
    if words[0] != "gh":
        return False
    arguments = _arguments(words)
    if arguments[:2] == ["auth", "status"] or arguments[:1] == ["status"]:
        return False
    is_reading = arguments[1:2] and arguments[1] in {"list", "view", "status", "diff"}
    return not is_reading or arguments[0] == "api"


_CONTAINER_CHANGES = frozenset({"rm", "rmi", "stop", "kill", "restart", "down", "prune"})


def _changes_containers(words: Words) -> bool:
    is_container_tool = words[0] in {"docker", "podman", "docker-compose", "podman-compose"}
    return is_container_tool and not _CONTAINER_CHANGES.isdisjoint(words)


def _stops_a_session(words: Words) -> bool:
    return words[0] in {"jarvia", "jarvia.cli"} and _arguments(words)[:2] == ["session", "stop"]


def _changes_the_start_at_login(words: Words) -> bool:
    if words[0] not in {"jarvia", "jarvia.cli"}:
        return False
    return _arguments(words)[:2] in (["service", "install"], ["service", "uninstall"])


def _may_update_jarvia(words: Words) -> bool:
    arguments = _arguments(words)
    if words[0] not in {"jarvia", "jarvia.cli"} or arguments[:1] != ["update"]:
        return False
    # The action can also come from a variable or from `xargs`, where the guard cannot see it.
    return arguments[1:2] != ["status"]


def _may_change_a_setting(words: Words) -> bool:
    arguments = _arguments(words)
    if words[0] not in {"jarvia", "jarvia.cli"} or arguments[:1] != ["settings"]:
        return False
    # The action can be hidden here too.
    return arguments[1:2] not in (["get"], ["list"])


# Reading, drafting and marking mail is free. Sending, archiving and trashing need a yes.
_FREE_MAIL_ACTIONS = frozenset({"accounts", "unread", "search", "read", "draft"})
_FREE_MAIL_ACTIONS |= {"mark-read", "mark-unread"}


def _may_send_or_file_mail(words: Words) -> bool:
    arguments = _arguments(words)
    if words[0] not in {"jarvia", "jarvia.cli"} or arguments[:1] != ["mail"]:
        return False
    # As for the settings: an action that the guard cannot see, such as one from `xargs`,
    # needs a yes too.
    action = arguments[1] if len(arguments) > 1 else None
    return action not in _FREE_MAIL_ACTIONS


_CONFIRM_CHECKS: tuple[Callable[[Words], bool], ...] = (
    _may_change_a_setting,
    _may_send_or_file_mail,
    _changes_the_start_at_login,
    _may_update_jarvia,
    _is_risky_program,
    _changes_packages,
    _changes_services,
    _publishes_or_loses_git_work,
    _uses_github,
    _changes_containers,
    _stops_a_session,
)


def _changes_rights_widely(words: Words, folder: Path | None) -> bool:
    if words[0] not in {"chmod", "chown"}:
        return False
    # A small `-r` takes the right to read away, so only the capital letter means recursive.
    if _has_option(words, "R", "--recursive"):
        return True
    home = Path.home().resolve()
    # The first argument is the mode or the owner, but a mode such as `-x` looks like an option.
    has_mode_like_option = any(re.fullmatch(r"-[rwxXst]+", word) for word in words[1:])
    arguments = _arguments(words) if has_mode_like_option else _arguments(words)[1:]
    paths = [resolved_path(argument, folder) for argument in arguments]
    return any(path is None or not path.is_relative_to(home) for path in paths)


def _puts_a_file_elsewhere(words: Words, paths: ProtectedPaths, folder: Path | None) -> bool:
    if words[0] not in {"mv", "cp"}:
        return False
    target = _target_of_mv_or_cp(words)
    return target is None or not paths.is_in_helper_folder(resolved_path(target, folder))


def _target_of_mv_or_cp(words: Words) -> str | None:
    for index, word in enumerate(words):
        if word.startswith("--t"):
            return word.partition("=")[2] or (words[index + 1] if index + 1 < len(words) else None)
        # The folder can also follow in the same word, as in `-vt/tmp`.
        if (option := re.fullmatch(r"-[a-zA-Z]*?t(.*)", word, re.DOTALL)) is not None:
            return option[1] or (words[index + 1] if index + 1 < len(words) else None)
    arguments = _arguments(words)
    return arguments[-1] if len(arguments) > 1 else None


def _empties_a_file_elsewhere(part: ShellPart, paths: ProtectedPaths, folder: Path | None) -> bool:
    return any(not _is_harmless_target(target, paths, folder) for target in part.emptied_files())


def _is_harmless_target(target: str, paths: ProtectedPaths, folder: Path | None) -> bool:
    if target in {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"}:
        return True
    path = resolved_path(target, folder)
    if path is None:
        return False
    return paths.is_in_helper_folder(path) or path.is_relative_to(Path("/tmp").resolve())

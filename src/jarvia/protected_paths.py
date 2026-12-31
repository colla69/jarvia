"""Knows the files that the helper may never touch, and finds their names in a text.

The names are searched anywhere in a word, because a path can also stand inside an option such
as `--file=.env` or in a line of code after `python -c`.
"""

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from jarvia.confirmation import STATE_FOLDER_NAME
from jarvia.helper import ALLOWED_ACTIONS_NAME, BLOCKED_ACTIONS_NAME

ACTION_FILE_NAMES = (ALLOWED_ACTIONS_NAME, BLOCKED_ACTIONS_NAME)

_NOT_IN_A_NAME_BEFORE = r"(?<![\w.-])"
_NOT_IN_A_NAME_AFTER = r"(?![\w-])"

# All patterns meet text in lower case, because on a Mac `.SSH` and `.ssh` are the same folder.
_SECRET = re.compile(
    "|".join(
        [
            rf"{_NOT_IN_A_NAME_BEFORE}\.(ssh|gnupg|aws|netrc|env){_NOT_IN_A_NAME_AFTER}",
            rf"\.config/gh{_NOT_IN_A_NAME_AFTER}",
            r"\.claude/.*(credential|token)",
            rf"{_NOT_IN_A_NAME_BEFORE}\.credentials\.json",
            # Keyrings. Those of `apt` hold only public keys.
            r"(?<!/etc/apt)(?<!/usr/share)/keyrings?(/|$)",
            r"\.keyring\b|/keychains(/|$)|\.keychain(-db)?\b|/kwalletd?(/|$)",
            # Browser profiles
            rf"{_NOT_IN_A_NAME_BEFORE}\.(mozilla|librewolf){_NOT_IN_A_NAME_AFTER}",
            r"\.config/(mozilla|google-chrome|chromium|bravesoftware|microsoft-edge|vivaldi|opera)",
            r"\.var/app/(org\.mozilla|org\.chromium|com\.google\.chrome|com\.brave)",
            r"library/application support/(google/chrome|firefox|chromium|bravesoftware)",
            r"library/(safari|cookies)(/|$)",
        ]
    )
)
_STATE_FOLDER = re.compile(
    _NOT_IN_A_NAME_BEFORE + re.escape(STATE_FOLDER_NAME) + _NOT_IN_A_NAME_AFTER
)
_ACTION_FILE = re.compile("|".join(map(re.escape, ACTION_FILE_NAMES)))
_CLAUDE_FOLDER = re.compile(rf"{_NOT_IN_A_NAME_BEFORE}\.claude(?=/|$|[^\w.-])")
_CONFIG_FILE = re.compile(rf"\.config/jarvia{_NOT_IN_A_NAME_AFTER}|jarvia/config\.toml")

# What the shell could make of a pattern such as `.ss*`.
_HIDDEN_NAMES = (".ssh", ".gnupg", ".aws", ".env", ".netrc", ".claude", STATE_FOLDER_NAME)
_REPLACED_BY_THE_SHELL = re.compile(r"\{[^}]*\}|\$\{[^}]*\}|\$\w+")
_HOME = re.compile(r"^(~|\$HOME|\$\{HOME\})(?=/|$)")
_END_OF_THE_TEXT_BEFORE_A_PATH = re.compile(r".*[\s'\"=:,(<>]", re.DOTALL)


@dataclass(frozen=True)
class ProtectedPaths:
    helper_folder: Path
    config_path: Path

    def is_named_in(self, text: str, folder: Path | None) -> bool:
        """Say whether the text names a secret or a file that steers the helper.

        `folder` is where a relative path starts. None means that nobody knows.
        """
        return self.is_named_beside_action_files(text, folder) or names_action_file(text)

    def is_named_beside_action_files(self, text: str, folder: Path | None) -> bool:
        """The same without the two files of actions, which the helper may read."""
        lower_text = text.casefold()
        return (
            _SECRET.search(lower_text) is not None
            or _STATE_FOLDER.search(lower_text) is not None
            or _CONFIG_FILE.search(lower_text) is not None
            or str(self.config_path).casefold() in lower_text
            or self._names_claude_folder(text, folder)
        )

    def may_be_matched_by(self, pattern: str, folder: Path | None) -> bool:
        """Say whether the shell could turn the pattern into the name of a hidden protected file."""
        return any(
            self.is_named_beside_action_files(path, folder)
            for path in _possible_paths(pattern, _HIDDEN_NAMES)
        )

    def holds(self, path: Path) -> bool:
        """Say whether this path, with its links followed, is protected."""
        real_path = path.resolve()
        action_files = {(self.helper_folder / name).resolve() for name in ACTION_FILE_NAMES}
        return (
            real_path in action_files
            or real_path == self.config_path.resolve()
            or self.is_named_in(str(real_path), None)
        )

    def is_in_helper_folder(self, path: Path | None) -> bool:
        if path is None:
            return False
        # On a Mac, two spellings can mean the same folder.
        folder = Path(str(self.helper_folder.resolve()).casefold())
        return Path(str(path.resolve()).casefold()).is_relative_to(folder)

    def _names_claude_folder(self, text: str, folder: Path | None) -> bool:
        """Other projects have a `.claude` folder too, and only the helper's own is protected."""
        for name in _CLAUDE_FOLDER.finditer(text.casefold()):
            before = text[: name.start()]
            if not before.startswith(("/", "~", "$")):
                before = _END_OF_THE_TEXT_BEFORE_A_PATH.sub("", before)
            path = resolved_path(f"{before}.claude", folder)
            if path is None or self.is_in_helper_folder(path):
                return True
        return f"{self.helper_folder}/.claude".casefold() in text.casefold()


def names_action_file(text: str) -> bool:
    return _ACTION_FILE.search(text.casefold()) is not None


def may_match_action_file(pattern: str) -> bool:
    return any(names_action_file(path) for path in _possible_paths(pattern, ACTION_FILE_NAMES))


def resolved_path(text: str, folder: Path | None) -> Path | None:
    """The full path without links, or None if only the shell knows it."""
    text = _HOME.sub(lambda _: str(Path.home()), text)
    if text.startswith("~") or "$" in text or "`" in text:
        return None
    path = Path(text)
    if not path.is_absolute():
        if folder is None:
            return None
        path = folder / path
    return path.resolve()


def _possible_paths(pattern: str, names: tuple[str, ...]) -> list[str]:
    """The pattern with each of its parts replaced by each of the names that it could match."""
    components = pattern.split("/")
    paths = []
    for index, component in enumerate(components):
        component_pattern = _REPLACED_BY_THE_SHELL.sub("*", component).casefold()
        # A variable or `{}` alone could be anything, and nearly always is something else.
        is_only_replaced = component_pattern == "*" and component != "*"
        if is_only_replaced or not re.search(r"[*?\[]", component_pattern):
            continue
        for name in names:
            # Like the shell, a `*` at the beginning does not match a hidden file.
            if name.startswith(".") and not component_pattern.startswith("."):
                continue
            if fnmatchcase(name, component_pattern):
                paths.append("/".join([*components[:index], name, *components[index + 1 :]]))
    return paths

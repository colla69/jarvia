"""Knows the files that the helper may never touch, and finds their names in a text.

The names are searched anywhere in a word, because a path can also stand inside an option such
as `--file=.env` or in a line of code after `python -c`.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from jarvia.confirmation import STATE_FOLDER_NAME
from jarvia.helper import (
    ALLOWED_ACTIONS_NAME,
    BLOCKED_ACTIONS_NAME,
    CONFIG_NAME,
    INSTALL_FOLDER_NAME,
)

_ACTION_FILE_NAMES = (ALLOWED_ACTIONS_NAME, BLOCKED_ACTIONS_NAME)
# Only the owner changes these files. The helper may read them.
_OWNER_FILE_NAMES = (*_ACTION_FILE_NAMES, CONFIG_NAME)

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
_ACTION_FILE = re.compile("|".join(map(re.escape, _ACTION_FILE_NAMES)))
_CLAUDE_FOLDER = re.compile(rf"{_NOT_IN_A_NAME_BEFORE}\.claude(?=/|$|[^\w.-])")
_SETTINGS_FILE = re.compile(_NOT_IN_A_NAME_BEFORE + re.escape(CONFIG_NAME) + _NOT_IN_A_NAME_AFTER)
# Inside a sentence, `install/uninstall` means two words, but `install/versions` is still a path.
_INSTALLED_NAMES = r"(source|versions|current|previous|launcher|rolled-back|newest|lock)"
_TWO_WORDS_IN_A_SENTENCE = rf"(?<=\s){INSTALL_FOLDER_NAME}/(?!{_INSTALLED_NAMES})\w"
# Only beside a slash. The word alone is nearly always a part of a command or of a sentence.
_INSTALL_FOLDER = re.compile(
    rf"{_NOT_IN_A_NAME_BEFORE}(?!{_TWO_WORDS_IN_A_SENTENCE}){INSTALL_FOLDER_NAME}(?=/)"
    rf"|(?<=/){INSTALL_FOLDER_NAME}{_NOT_IN_A_NAME_AFTER}(?!\.\w)"
)

# What the shell could make of a pattern such as `.ss*`.
_HIDDEN_NAMES = (".ssh", ".gnupg", ".aws", ".env", ".netrc", ".claude", STATE_FOLDER_NAME)
_REPLACED_BY_THE_SHELL = re.compile(r"\{[^}]*\}|\$\{[^}]*\}|\$\w+")
_HOME = re.compile(r"^(~|\$HOME|\$\{HOME\})(?=/|$)")
_END_OF_THE_TEXT_BEFORE_A_PATH = re.compile(r".*[\s'\"=:,(<>]", re.DOTALL)
# In `~/x/{a.md,b.md`, the part `{a.md,`. The path of `b.md` is `~/x/b.md`.
_OTHER_NAMES_IN_AN_OPEN_LIST = re.compile(r"(\{([^{}]*,)?)+(?=[^{},]*$)")
# The part of an option before its value: `--file=x`, `-vt/tmp`, `-tfolder`.
_BEGINNING_OF_AN_OPTION = re.compile(r"^(--[\w-]+=|-[a-zA-Z]+?(?=[./~])|-[a-zA-Z])")


@dataclass(frozen=True)
class ProtectedPaths:
    helper_folder: Path

    def is_named_in(self, text: str, folder: Path | None) -> bool:
        """Say whether the text names a secret or a file that steers the helper.

        `folder` is where a relative path starts. None means that nobody knows.
        """
        return self.is_named_beside_owner_files(text, folder) or self.names_owner_file(text, folder)

    def is_named_beside_owner_files(self, text: str, folder: Path | None) -> bool:
        """The same without the actions and the settings, which the helper may read."""
        lower_text = text.casefold()
        return (
            _SECRET.search(lower_text) is not None
            or _STATE_FOLDER.search(lower_text) is not None
            or self._names_claude_folder(text, folder)
            or self._names_install_folder(text, folder)
        )

    def names_owner_file(self, text: str, folder: Path | None) -> bool:
        """Say whether the text names a file of actions or the settings file of the helper."""
        return _ACTION_FILE.search(text.casefold()) is not None or self._names_settings_file(
            text, folder
        )

    def may_be_matched_by(self, pattern: str, folder: Path | None) -> bool:
        """Say whether the shell could turn the pattern into the name of a protected file.

        This leaves the files of the owner out.
        """
        return any(
            self.is_named_beside_owner_files(path, folder)
            for path in _possible_paths(pattern, _HIDDEN_NAMES)
        ) or self._may_match_install_folder(pattern, folder)

    def is_install_folder(self, word: str, folder: Path | None) -> bool:
        """Say whether a word that stands for a file is the folder of the installed Jarvia."""
        name = _BEGINNING_OF_AN_OPTION.sub("", word)
        return name.casefold() == INSTALL_FOLDER_NAME and self._may_be_install_folder(name, folder)

    def is_in_install_folder(self, path: Path) -> bool:
        """Say whether this full path is the folder of the installed Jarvia or lies in it."""
        return path.resolve().is_relative_to(self._install_folder())

    def holds(self, path: Path) -> bool:
        """Say whether this path, with its links followed, is protected."""
        real_path = path.resolve()
        owner_files = {(self.helper_folder / name).resolve() for name in _OWNER_FILE_NAMES}
        return real_path in owner_files or self.is_named_in(str(real_path), None)

    def is_in_helper_folder(self, path: Path | None) -> bool:
        if path is None:
            return False
        # On a Mac, two spellings can mean the same folder.
        folder = Path(str(self.helper_folder.resolve()).casefold())
        return Path(str(path.resolve()).casefold()).is_relative_to(folder)

    def _names_claude_folder(self, text: str, folder: Path | None) -> bool:
        """Other projects have a `.claude` folder too, and only the helper's own is protected."""
        for name in _CLAUDE_FOLDER.finditer(text.casefold()):
            path = _path_that_ends_with(name, text, folder)
            if path is None or self.is_in_helper_folder(path):
                return True
        return f"{self.helper_folder}/.claude".casefold() in text.casefold()

    def _names_install_folder(self, text: str, folder: Path | None) -> bool:
        """Other projects have an `install` folder too, and only the helper's own is protected."""
        install_folder = self._install_folder()
        for name in _INSTALL_FOLDER.finditer(text.casefold()):
            path = _path_that_ends_with(name, text, folder)
            if path is None or _may_become(path, install_folder):
                return True
        # With a space in the path of the helper folder, the loop sees only the end of the path.
        own_path = re.escape(f"{self.helper_folder}/{INSTALL_FOLDER_NAME}".casefold())
        return re.search(own_path + _NOT_IN_A_NAME_AFTER, text.casefold()) is not None

    def _may_match_install_folder(self, pattern: str, folder: Path | None) -> bool:
        """Say whether the shell could turn a pattern such as `inst*` into the folder's name."""
        components = pattern.split("/")
        for index, component in enumerate(components):
            component_pattern = _REPLACED_BY_THE_SHELL.sub("*", component).casefold()
            # Without a letter, as in `*`, it means every file, and nearly always something else.
            has_a_letter = re.search(r"[a-z]", component_pattern) is not None
            if (
                has_a_letter
                and component_pattern != INSTALL_FOLDER_NAME
                and fnmatchcase(INSTALL_FOLDER_NAME, component_pattern)
                and self._may_be_install_folder(
                    "/".join([*components[:index], INSTALL_FOLDER_NAME]), folder
                )
            ):
                return True
        return False

    def _may_be_install_folder(self, path_text: str, folder: Path | None) -> bool:
        path = resolved_path(path_text, folder)
        return path is None or _may_become(path, self._install_folder())

    def _install_folder(self) -> Path:
        return (self.helper_folder / INSTALL_FOLDER_NAME).resolve()

    def _names_settings_file(self, text: str, folder: Path | None) -> bool:
        """Many programs have a `config.toml`, and only the one of the helper is protected."""
        settings_path = (self.helper_folder / CONFIG_NAME).resolve()
        for name in _SETTINGS_FILE.finditer(text.casefold()):
            path = _path_that_ends_with(name, text, folder)
            if path is None or _may_become(path, settings_path):
                return True
        return f"{self.helper_folder}/{CONFIG_NAME}".casefold() in text.casefold()

    def may_put_settings_file_in_helper_folder(
        self, words: Sequence[str], folder: Path | None
    ) -> bool:
        """Say whether the words name the file and the folder apart: `cp /tmp/config.toml .`"""
        if not any(map(mentions_settings_name, words)):
            return False
        other_words = [word for word in words if not mentions_settings_name(word)]
        values = [_BEGINNING_OF_AN_OPTION.sub("", word) for word in other_words]
        named_paths = [resolved_path(value, folder) for value in values if value]
        helper_folder = self.helper_folder.resolve()
        return any(path is not None and _may_become(path, helper_folder) for path in named_paths)


def mentions_settings_name(text: str) -> bool:
    """Say whether the text holds the name of the settings file, in whatever folder."""
    return _SETTINGS_FILE.search(text.casefold()) is not None


def _may_become(path: Path, protected_path: Path) -> bool:
    """Say whether the two are the same, also after the shell replaced a pattern in the first."""
    protected_text = str(protected_path).casefold()
    pattern = _REPLACED_BY_THE_SHELL.sub("*", str(path)).casefold()
    return str(path).casefold() == protected_text or fnmatchcase(protected_text, pattern)


def may_match_owner_file(pattern: str) -> bool:
    """Say whether the shell could turn the pattern into the name of a file of the owner."""
    return bool(_possible_paths(pattern, _OWNER_FILE_NAMES))


def _path_that_ends_with(name: re.Match[str], text: str, folder: Path | None) -> Path | None:
    """The full path of a name that was found in the text, or None if only the shell knows it."""
    before = _OTHER_NAMES_IN_AN_OPEN_LIST.sub("", text[: name.start()])
    if not before.startswith(("/", "~", "$")):
        before = _END_OF_THE_TEXT_BEFORE_A_PATH.sub("", before)
    return resolved_path(before + name[0], folder)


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

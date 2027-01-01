"""Knows the two groups of files that the guard protects, and finds their names in a text.

A login or a token: the helper never reads or changes it. The guard's own files: the installed
Jarvia in `install/`, `blocked-actions.txt` and the two settings files of Claude Code in the
helper folder. The helper may read them, and never changes them.

The names are searched anywhere in a word, because a path can also stand inside an option such
as `--file=.env` or in a line of code after `python -c`.
"""

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from jarvia.helper import BLOCKED_ACTIONS_NAME, INSTALL_FOLDER_NAME

# A line in one of these can turn the hook of the guard off.
_HOOK_SETTINGS_NAMES = ("settings.json", "settings.local.json")
_CLAUDE_FOLDER_NAME = ".claude"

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
_BLOCKED_ACTIONS = re.compile(re.escape(BLOCKED_ACTIONS_NAME))
_HOOK_SETTINGS = re.compile(
    rf"{_NOT_IN_A_NAME_BEFORE}\.claude/settings(\.local)?\.json{_NOT_IN_A_NAME_AFTER}"
)
# Inside a sentence, `install/uninstall` means two words, but `install/versions` is still a path.
_INSTALLED_NAMES = r"(source|versions|current|previous|launcher|rolled-back|newest|lock)"
_TWO_WORDS_IN_A_SENTENCE = rf"(?<=\s){INSTALL_FOLDER_NAME}/(?!{_INSTALLED_NAMES})\w"
# Only beside a slash. The word alone is nearly always a part of a command or of a sentence.
_INSTALL_FOLDER = re.compile(
    rf"{_NOT_IN_A_NAME_BEFORE}(?!{_TWO_WORDS_IN_A_SENTENCE}){INSTALL_FOLDER_NAME}(?=/)"
    rf"|(?<=/){INSTALL_FOLDER_NAME}{_NOT_IN_A_NAME_AFTER}(?!\.\w)"
)

# What the shell could make of a pattern such as `.ss*`.
_HIDDEN_SECRET_NAMES = (".ssh", ".gnupg", ".aws", ".env", ".netrc")
# What the shell could make of a pattern such as `.cl*/settings.json` or `*-actions.txt`.
_GUARD_FILE_NAMES = (_CLAUDE_FOLDER_NAME, BLOCKED_ACTIONS_NAME, *_HOOK_SETTINGS_NAMES)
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

    def names_a_secret(self, text: str) -> bool:
        """Say whether the text names a login or a token, in whatever folder."""
        return _SECRET.search(text.casefold()) is not None

    def may_match_a_secret(self, pattern: str) -> bool:
        """Say whether the shell could turn the pattern into the name of a login or a token."""
        return any(
            self.names_a_secret(path) for path in _possible_paths(pattern, _HIDDEN_SECRET_NAMES)
        )

    def names_a_guard_file(self, text: str, folder: Path | None) -> bool:
        """Say whether the text names one of the guard's own files, or a file in `install/`.

        `folder` is where a relative path starts. None means that nobody knows.
        """
        return (
            _BLOCKED_ACTIONS.search(text.casefold()) is not None
            or self._names_hook_settings(text, folder)
            or self._names_install_folder(text, folder)
            or self._resolves_to_a_guard_file(text, folder)
        )

    def may_match_a_guard_file(self, pattern: str, folder: Path | None) -> bool:
        """Say whether the shell could turn the pattern into a guard file or a folder of one.

        In a known folder, only the helper's own `blocked-actions.txt` counts, so that
        `rm -rf build/*` runs in any other folder.
        """
        if self._may_match_install_folder(pattern, folder):
            return True
        for path in _possible_paths(pattern, _GUARD_FILE_NAMES):
            if folder is None and self.names_a_guard_file(path, folder):
                return True
            if (
                self._names_hook_settings(path, folder)
                or self._names_install_folder(path, folder)
                or self._resolves_to_a_guard_file(path, folder)
                or self._may_hold_a_guard_file(path, folder)
            ):
                return True
        return False

    def _resolves_to_a_guard_file(self, text: str, folder: Path | None) -> bool:
        """The bare word `install` is left out: in `pip install x` it is not a path.

        Removing or moving the folder `install`, or writing into it, is checked elsewhere.
        """
        path = resolved_path(_BEGINNING_OF_AN_OPTION.sub("", text), folder)
        if path is None or _folded(path) == _folded(self._install_folder()):
            return False
        return self._is_a_guard_file(path)

    def holds_a_guard_file(self, word: str, folder: Path | None) -> bool:
        """Say whether the word names a folder that holds a guard file, such as `.claude`."""
        path = resolved_path(_BEGINNING_OF_AN_OPTION.sub("", word), folder)
        if path is None:
            return False
        return any(
            guard_file.is_relative_to(_folded(path)) for guard_file in self._guard_file_paths()
        )

    def may_put_a_guard_file_in_place(self, words: list[str], folder: Path | None) -> bool:
        """Say whether the words name a guard file and its folder apart.

        An example is `cp /tmp/x/settings.json .claude`.
        """
        values = [_BEGINNING_OF_AN_OPTION.sub("", word) for word in words]
        named_folders = [resolved_path(value, folder) for value in values if value]
        for guard_file in self._guard_file_paths():
            if any(Path(value).name.casefold() == guard_file.name for value in values) and any(
                named_folder is not None and _folded(named_folder) == guard_file.parent
                for named_folder in named_folders
            ):
                return True
        return False

    def is_install_folder(self, word: str, folder: Path | None) -> bool:
        """Say whether a word that stands for a file is the folder of the installed Jarvia."""
        name = _BEGINNING_OF_AN_OPTION.sub("", word)
        return name.casefold() == INSTALL_FOLDER_NAME and self._may_be_install_folder(name, folder)

    def is_in_install_folder(self, path: Path) -> bool:
        """Say whether this full path is the folder of the installed Jarvia or lies in it."""
        return _folded(path).is_relative_to(_folded(self._install_folder()))

    def _is_a_guard_file(self, path: Path | None) -> bool:
        if path is None:
            return False
        return _folded(path) in self._guard_file_paths() or self.is_in_install_folder(path)

    def _may_hold_a_guard_file(self, path_text: str, folder: Path | None) -> bool:
        path = resolved_path(path_text, folder)
        return path is not None and self.holds_a_guard_file(str(path), None)

    def _guard_file_paths(self) -> set[Path]:
        claude_folder = self.helper_folder / _CLAUDE_FOLDER_NAME
        paths = [self.helper_folder / BLOCKED_ACTIONS_NAME, self._install_folder()]
        paths += [claude_folder / name for name in _HOOK_SETTINGS_NAMES]
        return {_folded(path) for path in paths}

    def _names_hook_settings(self, text: str, folder: Path | None) -> bool:
        """Other projects have these files too, and only the helper's own are protected."""
        claude_folder = self.helper_folder / _CLAUDE_FOLDER_NAME
        own_files = [claude_folder / name for name in _HOOK_SETTINGS_NAMES]
        for name in _HOOK_SETTINGS.finditer(text.casefold()):
            path = _path_that_ends_with(name, text, folder)
            if path is None or any(_may_become(path, own_file.resolve()) for own_file in own_files):
                return True
        # With a space in the path of the helper folder, the loop sees only the end of the path.
        return any(str(own_file).casefold() in text.casefold() for own_file in own_files)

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


def _folded(path: Path) -> Path:
    """On a Mac, two spellings can mean the same file."""
    return Path(str(path.resolve()).casefold())


def _may_become(path: Path, protected_path: Path) -> bool:
    """Say whether the two are the same, also after the shell replaced a pattern in the first."""
    protected_text = str(protected_path).casefold()
    pattern = _REPLACED_BY_THE_SHELL.sub("*", str(path)).casefold()
    return str(path).casefold() == protected_text or fnmatchcase(protected_text, pattern)


def _path_that_ends_with(name: re.Match[str], text: str, folder: Path | None) -> Path | None:
    """The full path of a name that was found in the text, or None if only the shell knows it."""
    before = _OTHER_NAMES_IN_AN_OPEN_LIST.sub("", text[: name.start()])
    if not before.startswith(("/", "~", "$")):
        before = _END_OF_THE_TEXT_BEFORE_A_PATH.sub("", before)
    return resolved_path(before + name[0], folder)


def resolved_path(text: str, folder: Path | None) -> Path | None:
    """The full path without links, or None if only the shell knows it."""
    text = _HOME.sub(lambda _: str(Path.home()), text)
    if not text or text.startswith("~") or "$" in text or "`" in text:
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

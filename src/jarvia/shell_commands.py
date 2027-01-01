"""Splits a shell command into the parts that the shell would run one by one.

`shlex` cannot do this, because it does not say whether a `;` or a `>` stood in quotes.
"""

import re
from dataclasses import dataclass, field

_SEPARATOR = re.compile(r"&&|\|\||\|&|;|\||&|\n|\(|\)")
_REDIRECTION = re.compile(r"&>>|&>|>>|>\||>&|>|<<<|<<-|<<|<&|<>|<")
_OPERATORS_THAT_ONLY_READ = frozenset({"<", "<<", "<<-", "<<<", "<&"})
_CHARACTERS_THE_SHELL_REPLACES = frozenset("*?[{$")


class UnclearCommand(ValueError):
    """The command holds quotes or a here-document that this module cannot read."""


@dataclass
class ShellPart:
    """One simple command, such as `ls -a > files.txt`."""

    # What stands between the part before and this one, or "" for the first part.
    separator: str
    text: str = ""
    # Without quotes and backslashes, and without the redirections.
    words: list[str] = field(default_factory=list)
    # Those words and file names in which the shell replaces a `*`, a variable or the like.
    replaced_words: set[str] = field(default_factory=set)
    # Pairs of an operator and a file name, such as (">", "files.txt").
    redirections: list[tuple[str, str]] = field(default_factory=list)
    # The lines between `<<EOF` and `EOF`. They are the input of the command, not commands.
    here_documents: list[str] = field(default_factory=list)

    def written_files(self) -> list[str]:
        """The files that this part writes into with `>`, `>>` and the like."""
        return [
            target
            for operator, target in self.redirections
            if operator not in _OPERATORS_THAT_ONLY_READ and not _is_open_file(operator, target)
        ]

    def all_words(self) -> list[str]:
        return self.words + [target for _, target in self.redirections]


def _is_open_file(operator: str, target: str) -> bool:
    """Say whether the target is a number or a dash, as in `2>&1`."""
    return operator == ">&" and re.fullmatch(r"\d*-?", target) is not None


def split_command(command: str) -> list[ShellPart]:
    """Split at `;`, `&&`, `||`, `|`, `&`, line breaks and brackets, but never inside quotes."""
    return _Splitter(command.replace("\\\n", "")).split()


class _Splitter:
    def __init__(self, command: str) -> None:
        self._command = command
        self._position = 0
        self._parts = [ShellPart(separator="")]
        self._part_start = 0
        self._word: str | None = None
        self._word_is_replaced = False
        self._word_is_quoted = False
        self._waiting_redirection: str | None = None
        # Pairs of a part and the word that ends its here-document.
        self._expected_here_documents: list[tuple[ShellPart, str]] = []

    def split(self) -> list[ShellPart]:
        while self._position < len(self._command):
            self._read_next()
        self._end_part()
        if self._expected_here_documents:
            raise UnclearCommand("a here-document has no lines")
        return [part for part in self._parts if part.text or part.separator]

    def _read_next(self) -> None:
        character = self._command[self._position]
        if character == "\\":
            self._add_to_word(self._command[self._position + 1 : self._position + 2])
            self._word_is_quoted = True
            self._position += 2
        elif character == "'":
            self._read_single_quotes()
        elif character == '"':
            self._read_double_quotes()
        elif character == "#" and self._word is None:
            line_end = self._command.find("\n", self._position)
            self._position = len(self._command) if line_end == -1 else line_end
        # Before the separators, because `&>` and `>|` hold one.
        elif redirection := _REDIRECTION.match(self._command, self._position):
            self._start_redirection(redirection[0])
        elif separator := _SEPARATOR.match(self._command, self._position):
            self._end_part()
            self._position = separator.end()
            if separator[0] == "\n":
                self._read_here_documents()
            self._part_start = self._position
            self._parts.append(ShellPart(separator[0]))
        elif character.isspace():
            self._end_word()
            self._position += 1
        else:
            self._add_to_word(character)
            self._word_is_replaced |= character in _CHARACTERS_THE_SHELL_REPLACES
            self._position += 1

    def _read_here_documents(self) -> None:
        for part, last_line in self._expected_here_documents:
            # `<<-` allows tabs before the last line.
            end = re.compile(rf"^\t*{re.escape(last_line)}$", re.MULTILINE).search(
                self._command, self._position
            )
            if end is None:
                raise UnclearCommand("a here-document has no end")
            part.here_documents.append(self._command[self._position : end.start()])
            self._position = end.end()
        self._expected_here_documents = []

    def _read_single_quotes(self) -> None:
        if self._command[self._position - 1 : self._position] == "$":
            raise UnclearCommand("$'...' can hide any character")
        end = self._command.find("'", self._position + 1)
        if end == -1:
            raise UnclearCommand("a quote is not closed")
        self._add_to_word(self._command[self._position + 1 : end])
        self._word_is_quoted = True
        self._position = end + 1

    def _read_double_quotes(self) -> None:
        self._add_to_word("")
        self._word_is_quoted = True
        self._position += 1
        while self._position < len(self._command):
            character = self._command[self._position]
            if character == '"':
                self._position += 1
                return
            if character == "\\" and self._command[self._position + 1 : self._position + 2] in (
                *'$`"\\',
            ):
                self._position += 1
                character = self._command[self._position]
            elif character == "$":
                self._word_is_replaced = True
            self._add_to_word(character)
            self._position += 1
        raise UnclearCommand("a quote is not closed")

    def _start_redirection(self, operator: str) -> None:
        # The number in `2>` says what is redirected, so it is no word of the command.
        if self._word is not None and self._word.isdigit() and not self._word_is_quoted:
            self._word = None
        self._end_word()
        self._waiting_redirection = operator
        self._position += len(operator)

    def _add_to_word(self, text: str) -> None:
        self._word = (self._word or "") + text

    def _end_word(self) -> None:
        if self._word is None:
            return
        part = self._parts[-1]
        if self._waiting_redirection is None:
            part.words.append(self._word)
        else:
            part.redirections.append((self._waiting_redirection, self._word))
            if self._waiting_redirection in {"<<", "<<-"}:
                self._expected_here_documents.append((part, self._word))
            self._waiting_redirection = None
        if self._word_is_replaced:
            part.replaced_words.add(self._word)
        self._word = None
        self._word_is_replaced = False
        self._word_is_quoted = False

    def _end_part(self) -> None:
        self._end_word()
        self._waiting_redirection = None
        self._parts[-1].text = self._command[self._part_start : self._position].strip()

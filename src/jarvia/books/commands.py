"""The spoken commands of the reader, such as "pause" and "back two sentences"."""

import re
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from threading import Lock

from jarvia.books.book import Book, RefusedBook, UnreadableBook
from jarvia.books.library import Library
from jarvia.books.numbers import number_in
from jarvia.books.reader import Reader
from jarvia.confirmation import is_yes
from jarvia.ports import Speaker

MOST_NAMED_BOOKS = 3
SPEED_STEP_IN_PERCENT = 10

LibrarySource = Callable[[], Library | None]
"""Returns the library, or None while Jarvia still looks through the folder."""

_APOSTROPHES = str.maketrans("", "", "'’‘`")

_READ_BOOK = re.compile(
    r"\W*(?:please\W+)?read\s+(?:me\s+)?(?P<title>.+?)(?:\W+please)?\W*",
    re.IGNORECASE | re.DOTALL,
)
# Words that the owner may say around a title, although the title does not hold them.
_WORDS_AROUND_A_TITLE = frozenset({"a", "an", "the", "book", "one", "by"})

_NO = frozenset({"no", "nope", "no thanks", "none", "never mind", "cancel", "stop"})
_CHOICE = re.compile(
    r"(?:the |number )?(?:(?P<first>first|one|1)|(?P<second>second|two|2)|(?P<third>third|three|3))"
    r"(?: one)?"
)
_CHOICE_NAMES = ("first", "second", "third")


class ReaderReflex:
    """Obeys the commands of the reader at once.

    While no book is being read or paused, "stop" or "back" can mean something else, so only
    "read ..." and "continue reading" are commands then.

    Example:
        reflex = ReaderReflex(reader, lambda: library, speaker, speaking)
        reflex.handle("read The Made-Up Voyage")  # True
        reflex.handle("how is the build?")  # False, and the reading pauses
    """

    def __init__(
        self, reader: Reader, library: LibrarySource, speaker: Speaker, speaking: Lock
    ) -> None:
        self._reader = reader
        self._library = library
        self._speaker = speaker
        self._speaking = speaking
        # Takes the answer to the question that Jarvia just asked, and says whether it was one.
        self._take_answer: Callable[[str], bool] | None = None

    def handle(self, utterance: str) -> bool:
        with self._reader.held():
            take_answer = self._forget_question()
            command = self._command_in(utterance)
            if command is not None:
                command()
                return True
            if take_answer is not None and take_answer(utterance):
                return True
            # The reading must not go on in the moment before the brain gets the question.
            self._reader.go_on_later()
            return False

    def _command_in(self, utterance: str) -> Callable[[], None] | None:
        words = _spoken_words(utterance)
        if words in _COMMANDS_AT_ANY_TIME:
            return partial(_COMMANDS_AT_ANY_TIME[words], self)
        if words.startswith("read ") and (match := _READ_BOOK.fullmatch(utterance)):
            return partial(self._read_book, match["title"])
        if not self._reader.is_active:
            return None
        if words in _COMMANDS_WHILE_READING:
            return partial(_COMMANDS_WHILE_READING[words], self)
        for pattern, action in _NUMBERED_COMMANDS:
            match = pattern.fullmatch(words)
            number = number_in(match["number"]) if match else None
            if number is not None:
                return partial(action, self, number)
        return None

    # Books

    def _read_book(self, title: str) -> None:
        library = self._ready_library()
        if library is None:
            return
        books = _books_called(library, title)
        if not books:
            self._say("No book matches that.")
        elif len(books) == 1:
            self._start(books[0])
        else:
            self._ask_which(books)

    def _ask_which(self, books: Sequence[Book]) -> None:
        *first_names, last_name = [_name(book) for book in books[:MOST_NAMED_BOOKS]]
        if len(books) > MOST_NAMED_BOOKS:
            examples = f"{', '.join(first_names)} and {last_name}"
            question = f"{len(books)} books match, such as {examples}. Which one?"
        else:
            question = f"Which one: {', '.join(first_names)} or {last_name}?"

        def take_answer(utterance: str) -> bool:
            if _spoken_words(utterance) in _NO:
                self._say("Okay.")
                return True
            book = _chosen_book(books, utterance)
            if book is None:
                return False
            self._start(book)
            return True

        self._ask(question, take_answer)

    def _start(self, book: Book) -> None:
        if not self._opens(book):
            return
        if self._reader.is_at_the_end:
            self._reader.move_to_chapter(0)
        self._reader.go_on_from_title()

    def _continue_last_book(self) -> None:
        if self._reader.is_active:
            self._reader.go_on()
            return
        path = self._reader.last_book_path
        if path is None:
            self._say("There is no last book.")
            return
        book = self._book_at(path)
        if book is None or not self._opens(book):
            return
        if self._reader.is_at_the_end:
            self._reader.stop()
            self._say("That book is finished.")
        else:
            self._reader.go_on()

    def _go_to_newest_mark(self) -> None:
        mark = self._reader.newest_mark
        if mark is None:
            self._say("There is no bookmark.")
            return
        book = self._book_at(mark.book_path)
        if book is not None and self._opens(book):
            self._reader.move_to_place(mark.place)

    def _opens(self, book: Book) -> bool:
        """Open the book. If that fails, tell the owner and return False."""
        try:
            self._reader.open(book)
        except RefusedBook as refusal:
            self._say(str(refusal))
            return False
        except UnreadableBook:
            self._say("I can't open that book.")
            return False
        return True

    def _book_at(self, path: Path) -> Book | None:
        """The book with this path. If there is none, tell the owner."""
        if self._reader.is_active and self._reader.book.path == path:
            return self._reader.book
        library = self._ready_library()
        if library is None:
            return None
        book = next((book for book in library.books if book.path == path), None)
        if book is None:
            self._say("I can't find that book.")
        return book

    def _ready_library(self) -> Library | None:
        library = self._library()
        if library is None:
            self._say("Still looking through your books.")
        return library

    # Moving

    def _pause(self) -> None:
        self._reader.pause()
        self._say("Paused.")

    def _stop(self) -> None:
        self._reader.stop()
        self._say("Stopped.")

    def _back(self, count: int = 1) -> None:
        self._reader.go_back(count)

    def _skip(self, count: int = 1) -> None:
        self._reader.skip(count)

    def _back_a_paragraph(self) -> None:
        self._reader.move_to_paragraph_before()

    def _next_chapter(self) -> None:
        chapter = self._reader.chapter + 1
        if chapter == self._reader.chapter_count:
            self._say("This is the last chapter.")
        else:
            self._reader.move_to_chapter(chapter)

    def _previous_chapter(self) -> None:
        chapter = self._reader.chapter
        if chapter == 0:
            self._say("This is the first chapter.")
        else:
            self._reader.move_to_chapter(chapter - 1)

    def _restart_chapter(self) -> None:
        self._reader.move_to_chapter(self._reader.chapter)

    def _go_to_chapter(self, number: int) -> None:
        chapter = self._reader.chapter_called(number)
        if chapter is None:
            self._say("There is no such chapter.")
        else:
            self._reader.move_to_chapter(chapter)

    def _ask_to_start_over(self) -> None:
        def take_answer(utterance: str) -> bool:
            if _spoken_words(utterance) in _NO:
                self._say("Okay.")
                return True
            if not is_yes(utterance):
                return False
            self._reader.move_to_chapter(0)
            return True

        self._ask("Start from the beginning?", take_answer)

    # Questions about the book

    def _say_where_we_are(self) -> None:
        reader = self._reader
        self._say(f"{reader.book.title}, {reader.heading}, {reader.percent_of_chapter} percent.")

    def _say_what_we_read(self) -> None:
        self._say(f"{_name(self._reader.book)}.")

    def _say_what_is_left(self) -> None:
        minutes = round(self._reader.minutes_left_in_chapter)
        if minutes == 0:
            self._say("Less than a minute.")
        else:
            self._say(f"About {minutes} minute{'' if minutes == 1 else 's'}.")

    def _remember_place(self) -> None:
        self._reader.remember_place()
        self._say("Bookmark set.")

    def _read_slower(self) -> None:
        self._change_speed(-SPEED_STEP_IN_PERCENT)

    def _read_faster(self) -> None:
        self._change_speed(SPEED_STEP_IN_PERCENT)

    def _change_speed(self, percent_points: int) -> None:
        self._reader.change_speed(percent_points)
        self._say("No effect in text yet.")

    # Speaking

    def _ask(self, question: str, take_answer: Callable[[str], bool]) -> None:
        self._say(question)
        # The reading waits until the owner says anything.
        self._reader.hold()
        self._take_answer = take_answer

    def _forget_question(self) -> Callable[[str], bool] | None:
        take_answer = self._take_answer
        if take_answer is not None:
            self._take_answer = None
            self._reader.release()
        return take_answer

    def _say(self, text: str) -> None:
        with self._speaking:
            self._speaker.say(text)


_COMMANDS_AT_ANY_TIME: dict[str, Callable[[ReaderReflex], None]] = {
    "continue reading": ReaderReflex._continue_last_book,
    "read slower": ReaderReflex._read_slower,
    "read faster": ReaderReflex._read_faster,
}

_COMMANDS_WHILE_READING: dict[str, Callable[[ReaderReflex], None]] = {
    **dict.fromkeys(["go on", "resume", "continue"], ReaderReflex._continue_last_book),
    **dict.fromkeys(["pause", "wait", "hold on"], ReaderReflex._pause),
    **dict.fromkeys(["stop", "stop reading", "thats enough"], ReaderReflex._stop),
    **dict.fromkeys(["back", "go back", "again", "repeat that"], ReaderReflex._back),
    **dict.fromkeys(["back a paragraph", "last paragraph again"], ReaderReflex._back_a_paragraph),
    **dict.fromkeys(["skip", "next sentence"], ReaderReflex._skip),
    "next chapter": ReaderReflex._next_chapter,
    "previous chapter": ReaderReflex._previous_chapter,
    **dict.fromkeys(["start of the chapter", "restart the chapter"], ReaderReflex._restart_chapter),
    **dict.fromkeys(["start over", "from the beginning"], ReaderReflex._ask_to_start_over),
    **dict.fromkeys(["where are we", "where am i"], ReaderReflex._say_where_we_are),
    "what are we reading": ReaderReflex._say_what_we_read,
    **dict.fromkeys(
        ["how long is this chapter", "how much is left"], ReaderReflex._say_what_is_left
    ),
    **dict.fromkeys(["bookmark this", "remember this place"], ReaderReflex._remember_place),
    "go to my bookmark": ReaderReflex._go_to_newest_mark,
}

_NUMBER = r"(?P<number>\d{1,6}|[a-z]+)"
_NUMBERED_COMMANDS: tuple[tuple[re.Pattern[str], Callable[[ReaderReflex, int], None]], ...] = (
    (re.compile(rf"(?:go )?back {_NUMBER} sentences?"), ReaderReflex._back),
    (re.compile(rf"{_NUMBER} sentences? back"), ReaderReflex._back),
    (re.compile(rf"skip {_NUMBER} sentences?"), ReaderReflex._skip),
    (re.compile(rf"chapter {_NUMBER}"), ReaderReflex._go_to_chapter),
)


def _spoken_words(utterance: str) -> str:
    """The words in small letters, without punctuation and without a "please" around them."""
    text = utterance.casefold().translate(_APOSTROPHES)
    words = "".join(character if character.isalnum() else " " for character in text).split()
    if words and words[0] == "please":
        words = words[1:]
    if words and words[-1] == "please":
        words = words[:-1]
    return " ".join(words)


def _books_called(library: Library, title: str) -> list[Book]:
    books = library.find(title) or library.find(_without_words_around_a_title(title))
    # Otherwise nobody could choose "Voyage" while there is a "Voyage Home".
    exact_matches = [book for book in books if _spoken_words(book.title) == _spoken_words(title)]
    return exact_matches if len(exact_matches) == 1 else books


def _chosen_book(books: Sequence[Book], answer: str) -> Book | None:
    if match := _CHOICE.fullmatch(_spoken_words(answer)):
        index = _CHOICE_NAMES.index(match.lastgroup)
        return books[index] if index < len(books) else None
    matches = _books_called(Library(tuple(books)), answer)
    return matches[0] if len(matches) == 1 else None


def _without_words_around_a_title(title: str) -> str:
    return " ".join(word for word in title.split() if word.lower() not in _WORDS_AROUND_A_TITLE)


def _name(book: Book) -> str:
    return f"{book.title} by {book.author}" if book.author else book.title

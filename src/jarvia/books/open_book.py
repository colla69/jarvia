"""The text of one book as a single row of sentences, so moving through it is counting."""

import re
from bisect import bisect_right

from jarvia.books.book import Book, Chapter, UnreadableBook
from jarvia.books.bookmarks import Place
from jarvia.books.numbers import number_in
from jarvia.books.sentences import sentences_in

WORDS_PER_MINUTE = 150
_UNTITLED_PART = "Untitled part"


class OpenBook:
    """A position is the number of a sentence in the whole book, from 0 to `end`.

    `end` is the position after the last sentence.

    Example:
        text = OpenBook(book)
        start = text.start_of(chapter=1)
        text.sentence(start)  # the first sentence of the second chapter
    """

    def __init__(self, book: Book) -> None:
        """Raise `UnreadableBook` if the file cannot be read or holds no text."""
        self.book = book
        self._headings: list[str] = []
        self._sentences: list[str] = []
        self._chapter_starts: list[int] = []
        self._paragraph_starts: list[int] = []
        chapters = book.chapters()
        has_titles = any(chapter.title for chapter in chapters)
        for number, chapter in enumerate(chapters, start=1):
            # Beside real titles, a made-up "Chapter 1" for a licence page would hide the real one.
            name_without_title = _UNTITLED_PART if has_titles else f"Chapter {number}"
            self._add_chapter(chapter, chapter.title or name_without_title)
        if not self._sentences:
            raise UnreadableBook("the book holds no text")

    @property
    def end(self) -> int:
        return len(self._sentences)

    @property
    def chapter_count(self) -> int:
        return len(self._headings)

    def sentence(self, position: int) -> str:
        return self._sentences[position]

    def heading_at(self, position: int) -> str:
        return self.heading_of(self.chapter_at(position))

    def chapter_at(self, position: int) -> int:
        return bisect_right(self._chapter_starts, position) - 1

    def start_of(self, chapter: int) -> int:
        return self._chapter_starts[chapter]

    def starts_chapter(self, position: int) -> bool:
        return position < self.end and self.start_of(self.chapter_at(position)) == position

    def chapter_called(self, number: int) -> int | None:
        """The chapter with this number in its heading, or else the one at this place in the book.

        A prologue would otherwise turn "chapter 3" into the second chapter.
        """
        for chapter, heading in enumerate(self._headings):
            if _number_of_chapter(heading) == number:
                return chapter
        chapters = [
            chapter for chapter, heading in enumerate(self._headings) if heading != _UNTITLED_PART
        ]
        return chapters[number - 1] if 1 <= number <= len(chapters) else None

    def start_of_paragraph_before(self, position: int) -> int:
        current_paragraph = bisect_right(self._paragraph_starts, position) - 1
        if position == self.end:
            current_paragraph += 1
        return self._paragraph_starts[max(current_paragraph - 1, 0)]

    def heading_of(self, chapter: int) -> str:
        return self._headings[chapter]

    def percent_before(self, position: int, chapter: int) -> int:
        """How much of the chapter comes before the position, which can be the chapter's end."""
        start = self.start_of(chapter)
        return 100 * (position - start) // (self._end_of(chapter) - start)

    def minutes_after(self, position: int, chapter: int) -> float:
        """The time from the position to the end of the chapter."""
        return minutes_to_read(" ".join(self._sentences[position : self._end_of(chapter)]))

    def place_of(self, position: int) -> Place:
        chapter = self.chapter_at(position)
        return Place(chapter, position - self.start_of(chapter))

    def position_of(self, place: Place) -> int:
        """The position of the place, or the nearest one if the file has changed since."""
        if place.chapter >= self.chapter_count:
            return 0
        return min(self.start_of(place.chapter) + place.sentence, self._end_of(place.chapter))

    def _add_chapter(self, chapter: Chapter, heading: str) -> None:
        self._headings.append(heading)
        self._chapter_starts.append(len(self._sentences))
        for paragraph in chapter.paragraphs:
            if sentences := sentences_in(paragraph):
                self._paragraph_starts.append(len(self._sentences))
                self._sentences.extend(sentences)
        if self._chapter_starts[-1] == len(self._sentences):
            # Every chapter needs a sentence, or two chapters would start at one position.
            self._paragraph_starts.append(len(self._sentences))
            self._sentences.append(heading)

    def _end_of(self, chapter: int) -> int:
        is_last = chapter + 1 == self.chapter_count
        return self.end if is_last else self.start_of(chapter + 1)


def minutes_to_read(text: str) -> float:
    return len(text.split()) / WORDS_PER_MINUTE


def _number_of_chapter(heading: str) -> int | None:
    """The number in a heading such as "Chapter 3: Home", "III." or "Three"."""
    words = re.findall(r"\w+", heading)
    if len(words) == 1:
        return number_in(words[0])
    if len(words) > 1 and words[0].lower() == "chapter":
        return number_in(words[1])
    return None

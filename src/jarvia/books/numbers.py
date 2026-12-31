"""Understands a number as the owner says it, or as a chapter heading shows it."""

_NUMBER_WORDS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty"
).split()
_NUMBER_BY_WORD = {word: number for number, word in enumerate(_NUMBER_WORDS, start=1)}

_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def number_in(word: str) -> int | None:
    """The number of digits such as "12", a word up to "twenty", or a Roman number in capitals."""
    if word.isdecimal():
        return int(word)
    if word and set(word) <= _ROMAN_VALUES.keys():
        return _roman_number(word)
    return _NUMBER_BY_WORD.get(word.lower())


def _roman_number(letters: str) -> int:
    values = [_ROMAN_VALUES[letter] for letter in letters]
    # A smaller value before a larger one is subtracted, as in "IX".
    return sum(
        -value if value < next_value else value
        for value, next_value in zip(values, [*values[1:], 0], strict=True)
    )

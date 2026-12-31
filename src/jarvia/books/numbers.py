"""Understands a number as the owner says it, or as a chapter heading shows it."""

_NUMBER_BY_WORD = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}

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

"""Which words of a partial hearing are sure, in plain Python without Qt."""


def sure_and_guessed(previous_text: str, current_text: str) -> tuple[str, str]:
    """Split `current_text` into the words that the last hearing gave too, and the rest.

    A word is sure when both texts begin with it, in the same place. Whisper often changes
    the last words of a partial hearing, and seldom the first ones.

    Example:
        sure_and_guessed("Is the bill", "Is the build green")  # ("Is the", "build green")
    """
    previous_words = previous_text.split()
    current_words = current_text.split()
    sure_count = 0
    for previous_word, current_word in zip(previous_words, current_words, strict=False):
        if previous_word != current_word:
            break
        sure_count += 1
    sure = " ".join(current_words[:sure_count])
    guessed = " ".join(current_words[sure_count:])
    return sure, guessed

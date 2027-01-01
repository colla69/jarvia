from jarvia.desk.heard_words import sure_and_guessed


def test_a_common_beginning_is_sure():
    assert sure_and_guessed("Is the", "Is the build") == ("Is the", "build")


def test_a_changed_word_and_all_after_it_are_guessed():
    assert sure_and_guessed("Is the bill red", "Is the build red") == ("Is the", "build red")


def test_without_a_previous_text_everything_is_a_guess():
    assert sure_and_guessed("", "Is the build") == ("", "Is the build")


def test_an_empty_current_text_gives_two_empty_texts():
    assert sure_and_guessed("Is the build", "") == ("", "")

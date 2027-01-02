from datetime import datetime

from jarvia.desk.state import DeskState, DeskStatus, TalkLine, Transcript, notification_text


def test_the_status_starts_idle():
    assert DeskStatus().state == DeskState.IDLE


def test_a_sent_line_makes_jarvia_think():
    status = DeskStatus()

    status.owner_sent()

    assert status.state == DeskState.THINKING


def test_a_sentence_without_sound_keeps_jarvia_thinking():
    status = DeskStatus()
    status.owner_sent()

    status.jarvia_said(window_is_visible=True)

    assert status.state == DeskState.THINKING


def test_jarvia_speaks_only_while_sound_plays_and_thinks_again_after_it_during_the_answer():
    status = DeskStatus()
    status.owner_sent()
    status.jarvia_said(window_is_visible=True)

    status.speaking_started()

    assert status.state == DeskState.SPEAKING
    status.speaking_ended()
    assert status.state == DeskState.THINKING


def test_a_spoken_notice_shows_speaking_and_then_idle():
    status = DeskStatus()
    status.jarvia_said(window_is_visible=True)

    status.speaking_started()

    assert status.state == DeskState.SPEAKING
    status.speaking_ended()
    assert status.state == DeskState.IDLE


def test_speaking_wins_over_an_unread_line():
    status = DeskStatus()
    status.jarvia_said(window_is_visible=False)

    status.speaking_started()

    assert status.state == DeskState.SPEAKING
    status.speaking_ended()
    assert status.state == DeskState.UNREAD


def test_listening_wins_over_speaking():
    status = DeskStatus()
    status.speaking_started()

    status.listening_started()

    assert status.state == DeskState.LISTENING
    status.listening_ended()
    assert status.state == DeskState.SPEAKING


def test_waiting_for_the_owner_again_makes_jarvia_idle():
    status = DeskStatus()
    status.owner_sent()
    status.jarvia_said(window_is_visible=True)
    status.speaking_started()
    status.speaking_ended()

    status.owner_awaited()

    assert status.state == DeskState.IDLE


def test_a_notice_in_the_visible_window_keeps_jarvia_idle():
    status = DeskStatus()

    status.jarvia_said(window_is_visible=True)

    assert status.state == DeskState.IDLE


def test_a_line_while_the_window_is_hidden_is_unread_until_the_window_opens():
    status = DeskStatus()
    status.owner_sent()
    status.jarvia_said(window_is_visible=False)
    status.owner_awaited()

    assert status.state == DeskState.UNREAD

    status.window_opened()

    assert status.state == DeskState.IDLE


def test_opening_the_window_during_an_answer_shows_the_answer():
    status = DeskStatus()
    status.owner_sent()
    status.jarvia_said(window_is_visible=False)

    status.window_opened()

    assert status.state == DeskState.THINKING


def test_a_failed_brain_wins_over_an_unread_line():
    status = DeskStatus()
    status.jarvia_said(window_is_visible=False)

    status.brain_failed()

    assert status.state == DeskState.FAILED


def test_a_failed_brain_stays_until_the_owner_sends_again():
    status = DeskStatus()

    status.brain_failed()

    assert status.state == DeskState.FAILED
    status.owner_awaited()
    assert status.state == DeskState.FAILED

    status.owner_sent()

    assert status.state == DeskState.THINKING


def test_jarvia_is_listening_while_an_utterance_is_recorded():
    status = DeskStatus()

    status.listening_started()

    assert status.state == DeskState.LISTENING
    status.listening_ended()
    assert status.state == DeskState.IDLE


def test_listening_wins_over_an_unread_line_but_not_over_a_failed_brain():
    status = DeskStatus()
    status.jarvia_said(window_is_visible=False)

    status.listening_started()

    assert status.state == DeskState.LISTENING
    status.brain_failed()
    assert status.state == DeskState.FAILED


def test_the_transcript_puts_an_empty_line_between_two_blocks():
    transcript = Transcript("Friday")

    transcript.add_owner_line("How is the build?")
    transcript.add_jarvia_line("It is done.")
    transcript.add_jarvia_line("Tests pass.")
    transcript.close_block()
    transcript.add_owner_line("Thanks")

    assert transcript.lines == [
        "You: How is the build?",
        "",
        "Friday: It is done.",
        "Friday: Tests pass.",
        "",
        "You: Thanks",
    ]


def test_a_notice_after_an_answer_is_a_block_of_its_own():
    transcript = Transcript("Friday")
    transcript.add_jarvia_line("It is done.")

    transcript.close_block()
    transcript.add_jarvia_line("The deploy has finished.")

    assert transcript.lines == ["Friday: It is done.", "", "Friday: The deploy has finished."]


def test_talk_lines_hold_speaker_time_and_the_start_of_each_block():
    times = iter(datetime(2030, 5, 1, 21, minute) for minute in (55, 56, 57, 58))
    transcript = Transcript("Friday", clock=lambda: next(times))

    transcript.add_owner_line("How is the build?", "alpha")
    transcript.add_jarvia_line("It is done.")
    transcript.add_jarvia_line("Tests pass.")
    transcript.close_block()
    transcript.add_jarvia_line("alpha is done.")

    assert transcript.talk_lines == [
        TalkLine("You to alpha", True, datetime(2030, 5, 1, 21, 55), "How is the build?", True),
        TalkLine("Friday", False, datetime(2030, 5, 1, 21, 56), "It is done.", True),
        TalkLine("Friday", False, datetime(2030, 5, 1, 21, 57), "Tests pass.", False),
        TalkLine("Friday", False, datetime(2030, 5, 1, 21, 58), "alpha is done.", True),
    ]


def test_lines_are_the_same_as_before():
    transcript = Transcript("Friday", clock=lambda: datetime(2030, 5, 1, 21, 58))

    transcript.add_owner_line("How is the build?")
    transcript.add_jarvia_line("It is done.")
    transcript.close_block()
    transcript.add_jarvia_line("alpha is done.")

    assert transcript.lines == [
        "You: How is the build?",
        "",
        "Friday: It is done.",
        "",
        "Friday: alpha is done.",
    ]


def test_a_short_notification_keeps_its_text():
    assert notification_text("It is done.") == "It is done."


def test_a_long_notification_is_cut_to_200_characters():
    text = notification_text("a" * 300)

    assert len(text) == 200
    assert text.endswith("…")


def test_a_line_to_a_connected_session_names_the_session():
    transcript = Transcript("Friday")

    transcript.add_owner_line("Run the tests.", "alpha")

    assert transcript.lines == ["You to alpha: Run the tests."]


def test_a_notification_shows_only_the_words_of_a_link():
    text = notification_text("engine: [issue 42](https://example.org/42), Gears, is now on-dev.")

    assert text == "engine: issue 42, Gears, is now on-dev."

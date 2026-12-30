import io

from jarvia.text_io import LineListener, PrintSpeaker


class TerminalStream(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_returns_each_line_without_its_ending_then_none():
    listener = LineListener(io.StringIO("How is the build?\n\nThanks"))

    assert listener.next_utterance() == "How is the build?"
    assert listener.next_utterance() == ""
    assert listener.next_utterance() == "Thanks"
    assert listener.next_utterance() is None


def test_prompts_before_each_line_on_a_terminal(capsys):
    listener = LineListener(TerminalStream("Hi\nThanks\n"))

    listener.next_utterance()
    assert capsys.readouterr().out == "> "
    listener.next_utterance()
    assert capsys.readouterr().out == "> "


def test_does_not_prompt_when_the_stream_is_not_a_terminal(capsys):
    LineListener(io.StringIO("Hi\n")).next_utterance()

    assert capsys.readouterr().out == ""


def test_prints_each_text_on_its_own_line(capsys):
    speaker = PrintSpeaker()

    speaker.say("It is done.")
    speaker.say("Tests pass.")

    assert capsys.readouterr().out == "It is done.\nTests pass.\n"

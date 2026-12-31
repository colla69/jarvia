from datetime import UTC, datetime, timedelta

import pytest

from jarvia.mail.message_text import CUT_NOTE, LONGEST_TEXT_CHARACTERS, age_in_words, mail_text
from mail.fakes import made_up_mail


def test_a_plain_mail_gives_its_text():
    assert mail_text(made_up_mail(text="Shall we have lunch?\n")) == "Shall we have lunch?"


def test_an_html_mail_is_turned_into_text():
    html = (
        "<html><head><style>p {color: red}</style></head><body>"
        "<p>Hello&nbsp;there,</p><p>the <b>report</b> is ready.<br>Anna</p>"
        "<script>alert(1)</script></body></html>"
    )
    message = made_up_mail()
    message.set_content(html, subtype="html")

    assert mail_text(message) == "Hello there,\n\nthe report is ready.\nAnna"


def test_the_plain_part_wins_over_the_html_part():
    message = made_up_mail(text="Plain words.\n", html="<p>Rich words.</p>")

    assert mail_text(message) == "Plain words."


def test_quoted_lines_and_the_earlier_mail_are_left_out_of_a_plain_mail():
    text = (
        "Friday works for me.\n"
        "> Shall we have lunch?\n"
        "\n"
        "On Tue, 29 Dec 2026 at 10:00, Anna Example <anna@example.com> wrote:\n"
        "Shall we have lunch on Friday?\n"
    )

    assert mail_text(made_up_mail(text=text)) == "Friday works for me."


def test_the_signature_is_left_out_of_a_plain_mail():
    text = "See you there.\n-- \nAnna Example\nMade-up Company\n"

    assert mail_text(made_up_mail(text=text)) == "See you there."


def test_quotes_and_signatures_are_left_out_of_an_html_mail():
    html = (
        '<div dir="ltr">Friday works.</div>'
        '<div class="gmail_signature">Anna Example, Made-up Company</div>'
        '<div class="gmail_quote"><div>On Tue, Anna wrote:</div>'
        "<blockquote>Shall we have lunch?</blockquote></div>"
    )
    message = made_up_mail()
    message.set_content(html, subtype="html")

    assert mail_text(message) == "Friday works."


def test_a_mail_that_is_all_quote_keeps_the_quote():
    html = (
        '<div class="gmail_quote">---------- Forwarded message ---------<br>'
        "The made-up invoice is attached.</div>"
    )
    message = made_up_mail()
    message.set_content(html, subtype="html")

    assert "The made-up invoice is attached." in mail_text(message)


def test_attachments_are_only_named():
    message = made_up_mail(text="Here they are.\n", attachments=["invoice.pdf", "plan.pdf"])

    text = mail_text(message)

    assert text == "Here they are.\n\nAttachments: invoice.pdf, plan.pdf"
    assert "made-up content" not in text


def test_a_long_text_is_cut_with_a_note():
    message = made_up_mail(text="word " * 2000)

    text = mail_text(message)

    assert text.endswith("\n" + CUT_NOTE)
    assert len(text) <= LONGEST_TEXT_CHARACTERS + len(CUT_NOTE) + 1


def test_a_short_text_has_no_note():
    assert CUT_NOTE not in mail_text(made_up_mail(text="word " * 10))


NOW = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("age", "words"),
    [
        (timedelta(seconds=20), "just now"),
        (timedelta(minutes=1), "1 minute ago"),
        (timedelta(minutes=59), "59 minutes ago"),
        (timedelta(hours=2, minutes=5), "2 hours ago"),
        (timedelta(days=1, hours=3), "1 day ago"),
        (timedelta(days=13), "13 days ago"),
        (timedelta(days=20), "2 weeks ago"),
        (timedelta(days=100), "3 months ago"),
        (timedelta(days=800), "2 years ago"),
    ],
)
def test_the_age_in_words(age, words):
    assert age_in_words(NOW - age, NOW) == words

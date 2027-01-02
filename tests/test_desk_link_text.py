from jarvia.desk.link_text import TextPiece, text_pieces, text_with_links, text_without_links

COLOUR = "#79c0ff"


def _link(address: str, words: str) -> str:
    return f'<a href="{address}" style="color: {COLOUR};">{words}</a>'


def test_a_line_cuts_into_plain_pieces_and_links():
    pieces = text_pieces("See [issue 42](https://example.org/42) or https://example.org.")

    assert pieces == [
        TextPiece("See "),
        TextPiece("issue 42", "https://example.org/42"),
        TextPiece(" or "),
        TextPiece("https://example.org", "https://example.org"),
        TextPiece("."),
    ]


def test_a_markdown_link_becomes_a_link():
    text = text_with_links("See [issue 42](https://example.org/42) now.", COLOUR)

    assert text == f"See {_link('https://example.org/42', 'issue 42')} now."


def test_a_bare_address_becomes_a_link():
    text = text_with_links("It is on http://example.org/a?b=1 now", COLOUR)

    address = "http://example.org/a?b=1"
    assert text == f"It is on {_link(address, address)} now"


def test_the_full_stop_after_an_address_is_not_part_of_it():
    first = "https://example.org/a"
    second = "https://example.org/wiki/Gear_(machine)"

    text = text_with_links(f"Go to {first}. Or ({first}), or {second}, then.", COLOUR)

    assert text == (
        f"Go to {_link(first, first)}. Or ({_link(first, first)}), "
        f"or {_link(second, second)}, then."
    )


def test_html_in_a_line_shows_as_it_is():
    text = text_with_links("Use <b>bold</b> & more\nnext line", COLOUR)

    assert text == "Use &lt;b&gt;bold&lt;/b&gt; &amp; more<br>next line"


def test_html_in_the_words_or_the_address_of_a_link_is_escaped():
    text = text_with_links("[<b>x</b>](https://example.org/?a=1&b='2')", COLOUR)

    assert text == _link("https://example.org/?a=1&amp;b=&#x27;2&#x27;", "&lt;b&gt;x&lt;/b&gt;")


def test_only_web_addresses_become_links():
    line = "Open [notes](file:///tmp/notes.txt) or [me](javascript:alert(1)) or ftp://example.org"

    text = text_with_links(line, COLOUR)

    assert "<a" not in text
    assert text == line


def test_without_links_only_the_words_stay():
    text = text_without_links("See [issue 42](https://example.org/42) on https://example.org.")

    assert text == "See issue 42 on https://example.org."

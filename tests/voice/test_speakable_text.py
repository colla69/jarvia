import pytest

from jarvia.voice.speakable_text import speakable_text


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Run this:\n```python\nprint(1)\n```", "Run this:\nprint(1)"),
        ("Read [the guide](https://example.org/guide).", "Read the guide."),
        ("It is on https://example.org/a/b?c=1 now.", "It is on a link now."),
        ("See www.example.org for more.", "See a link for more."),
        ("Go to https://example.org. Then wait.", "Go to a link. Then wait."),
        ("(see https://example.org/a)", "(see a link)"),
        (
            "engine: [issue 42](https://github.com/ada/engine/issues/42), Gears, is now on-dev.",
            "engine: issue 42, Gears, is now on-dev.",
        ),
        ("I saved /tmp/notes/plan.txt for you.", "I saved plan.txt for you."),
        ("Open ~/notes.txt please.", "Open notes.txt please."),
        ("Open ./build/ first.", "Open build first."),
        ("I changed src/jarvia/cli.py today.", "I changed cli.py today."),
        ("Yes and/or no.", "Yes and/or no."),
        ("It ends on 31/12/2026.", "It ends on 31/12/2026."),
        ("The meeting is on 12/31/2026.", "The meeting is on 12/31/2026."),
        ("Pick yes/no/maybe.", "Pick yes/no/maybe."),
        ("It runs 24/7/365.", "It runs 24/7/365."),
        ("Look in src/jarvia/ first.", "Look in jarvia first."),
        ("Call `split_into_sentences` now.", "Call split into sentences now."),
        ("The file `src/jarvia/cli.py` is long.", "The file cli.py is long."),
        ("This is **very** and __quite__ odd.", "This is very and quite odd."),
        ("This is *a bit* and _somewhat_ odd.", "This is a bit and somewhat odd."),
        ("Keep snake_case and 2 * 3 * 4.", "Keep snake_case and 2 * 3 * 4."),
        ("## Summary\nAll good.", "Summary\nAll good."),
        ("See issue #229 and #7.", "See issue 229 and 7."),
        ("#12 is done.", "12 is done."),
        ("Keep C# and &#39; and ##5.", "Keep C# and &#39; and ##5."),
        ("At 11:58, 68 % of 1,000 run 2.4.0.", "At 11:58, 68 % of 1,000 run 2.4.0."),
        ("- one\n* two\n1. three\n> four", "one\ntwo\nthree\nfour"),
        ("Done 🎉 and ✅ and 👍🏽 and 👨‍👩‍👧.", "Done and and and ."),
        ("Wait ⏰ and ⏳ and ⌚.", "Wait and and ."),
        ("", ""),
    ],
)
def test_prepares_the_text_for_speaking(text, spoken):
    assert speakable_text(text) == spoken

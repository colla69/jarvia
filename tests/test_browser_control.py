import pytest

from jarvia import browser_control
from jarvia.browser_control import (
    BrowserError,
    PageItem,
    browser_of_this_system,
    matching_items,
)


def item(number, name):
    return PageItem(number, "push button", name, (0, 0, number), "A made-up video site")


def test_words_match_in_any_case_and_order():
    items = [item(1, "Play Video"), item(2, "Pause"), item(3, "Video settings")]

    assert matching_items(items, ["VIDEO", "play"]) == [items[0]]
    assert matching_items(items, ["video"]) == [items[0], items[2]]
    assert matching_items(items, []) == items


def test_another_system_is_refused_in_one_sentence(monkeypatch):
    monkeypatch.setattr(browser_control.sys, "platform", "darwin")

    with pytest.raises(BrowserError) as refusal:
        browser_of_this_system()

    assert str(refusal.value) == (
        "Jarvia cannot read the browser on this system yet, only on Linux."
    )

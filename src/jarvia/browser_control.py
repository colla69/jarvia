"""Reading and using the tabs and the pages of a browser by name, the same on every system.

The helper reads the items of the open page, such as buttons, links and fields, each with a
number, and presses one by its number. This is quicker than a picture of the screen, and the
screen stays the fallback.

    browser = browser_of_this_system()
    items = matching_items(browser.items(), ["play"])
    browser.press(items[0])
"""

import sys
from dataclasses import dataclass
from typing import Protocol

TAB_ROLE = "page tab"
PASSWORD_ROLE = "password"


class BrowserError(Exception):
    """Why Jarvia could not read or use the browser, in one sentence for the owner."""


@dataclass(frozen=True)
class PageItem:
    """One tab, button, link or field. `path` holds the child indexes from the program down."""

    number: int
    role: str
    name: str
    path: tuple[int, ...]
    window_title: str
    is_selected: bool = False


class Browser(Protocol):
    """What one system offers. `jarvia.browser_linux` holds the one for Linux."""

    def tabs(self) -> list[PageItem]:
        """The tabs of every browser window, also the ones in the background."""
        ...

    def items(self) -> list[PageItem]:
        """The items that show in the page of each selected tab."""
        ...

    def press(self, item: PageItem) -> str:
        """Press the item, and give the title that its window has afterwards."""
        ...

    def focus(self, item: PageItem) -> bool:
        """Put the keyboard on the item, and say whether its window is now in front."""
        ...


def browser_of_this_system() -> Browser:
    if sys.platform == "linux":
        from jarvia.browser_linux import LinuxBrowser

        return LinuxBrowser()
    raise BrowserError("Jarvia cannot read the browser on this system yet, only on Linux.")


def matching_items(items: list[PageItem], words: list[str]) -> list[PageItem]:
    """The items whose name holds all the words, in any case and in any order."""
    lowered_words = [word.lower() for word in words]
    return [item for item in items if all(word in item.name.lower() for word in lowered_words)]

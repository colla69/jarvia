import stat

import pytest

from fakes import FakeDesktop
from jarvia.browser_control import PageItem
from jarvia.cli import main
from jarvia.commands import browser as browser_command


class FakeBrowser:
    """A browser with two tabs and a page of made-up items, which records each action."""

    def __init__(self):
        self.page = [
            PageItem(1, "push button", "Play", (0, 0, 1, 0), "Made-up video"),
            PageItem(2, "entry", "Search", (0, 0, 1, 1), "Made-up video"),
            PageItem(3, "password", "Password", (0, 0, 1, 2), "Made-up video"),
        ]
        self.window_in_front = True
        self.actions = []

    def tabs(self):
        return [
            PageItem(1, "page tab", "Made-up video", (0, 0, 0, 0), "Made-up video", True),
            PageItem(2, "page tab", "Made-up news", (0, 0, 0, 1), "Made-up video"),
        ]

    def items(self):
        return self.page

    def press(self, item):
        self.actions.append(("press", item.name))
        return "Made-up video - Browser"

    def focus(self, item):
        self.actions.append(("focus", item.name))
        return self.window_in_front


@pytest.fixture
def browser(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    fake_browser = FakeBrowser()
    monkeypatch.setattr(browser_command, "browser_of_this_system", lambda: fake_browser)
    return fake_browser


@pytest.fixture
def desktop(monkeypatch):
    fake_desktop = FakeDesktop()
    monkeypatch.setattr(browser_command, "desktop_of_this_system", lambda: fake_desktop)
    return fake_desktop


def test_tabs_prints_a_line_for_each_tab_and_marks_the_open_one(browser, capsys):
    assert main(["browser", "tabs"]) == 0

    assert capsys.readouterr().out.splitlines() == ["1 Made-up video (open)", "2 Made-up news"]


def test_tab_selects_the_tab_of_that_number(browser):
    main(["browser", "tabs"])

    assert main(["browser", "tab", "2"]) == 0

    assert browser.actions == [("press", "Made-up news")]


def test_press_uses_the_number_of_the_last_read(browser, capsys):
    main(["browser", "tabs"])
    main(["browser", "read"])
    capsys.readouterr()

    assert main(["browser", "press", "1"]) == 0

    assert browser.actions == [("press", "Play")]
    assert capsys.readouterr().out == "Made-up video - Browser\n"


def test_the_saved_items_are_readable_only_by_the_owner(browser, tmp_path):
    main(["browser", "read"])

    mode = (tmp_path / "screen" / "browser-items.json").stat().st_mode
    assert stat.S_IMODE(mode) == 0o600


def test_read_with_words_prints_only_the_matching_items(browser, capsys):
    assert main(["browser", "read", "SEARCH"]) == 0

    assert capsys.readouterr().out == "2 entry: Search\n"


def test_type_refuses_a_password_field(browser, desktop, capsys):
    main(["browser", "read"])

    assert main(["browser", "type", "3", "made-up"]) == 1

    assert "Jarvia types no password. The owner types it." in capsys.readouterr().err
    assert browser.actions == []
    assert desktop.actions == []


def test_type_focuses_the_field_and_writes_the_text(browser, desktop):
    main(["browser", "read"])

    assert main(["browser", "type", "2", "made-up", "song"]) == 0

    assert browser.actions == [("focus", "Search")]
    assert desktop.actions == [("paste", "made-up song", ["ctrl", "v"])]


def test_type_writes_nothing_when_the_browser_is_not_in_front(browser, desktop, capsys):
    browser.window_in_front = False
    main(["browser", "read"])

    assert main(["browser", "type", "2", "made-up"]) == 1

    assert "The browser is not in front." in capsys.readouterr().err
    assert desktop.actions == []


def test_every_action_is_refused_after_stop(browser, desktop, capsys):
    main(["browser", "read"])
    main(["screen", "stop"])
    capsys.readouterr()

    for action in [["tabs"], ["tab", "1"], ["read"], ["press", "1"], ["type", "2", "a"]]:
        assert main(["browser", *action]) == 1

    assert capsys.readouterr().err.count("The owner stopped the screen work.") == 5
    assert browser.actions == []
    assert desktop.actions == []


def test_a_long_page_is_cut_with_a_count(browser, capsys):
    browser.page = [
        PageItem(number, "link", f"Made-up video {number}", (0, 0, 1, number), "Made-up")
        for number in range(1, 161)
    ]

    assert main(["browser", "read"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 151
    assert lines[-1] == "... and 10 more; add words to narrow it"


def test_a_number_without_a_read_gives_one_line(browser, capsys):
    assert main(["browser", "press", "1"]) == 1

    assert capsys.readouterr().err.count("\n") == 1

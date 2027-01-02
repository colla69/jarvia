import stat

import pytest

from fakes import FakeDesktop
from jarvia.app_control import AppItem, Program
from jarvia.browser_control import PageItem
from jarvia.cli import main
from jarvia.commands import app as app_command
from jarvia.commands import browser as browser_command

SETTINGS = Program(1, "made-up settings", ("Made-up Settings",))
TERMINAL = Program(2, "made-up terminal", ("~ : made-up shell",))
EDITOR = Program(3, "made-up editor", ("notes.txt - Made-up Editor",))


def settings_item(number, role, name, can_press=True, is_in_terminal=False):
    return AppItem(
        number=number,
        role=role,
        name=name,
        path=(SETTINGS.index, 0, number),
        window_title="Made-up Settings",
        program_name=SETTINGS.name,
        can_press=can_press,
        is_in_terminal=is_in_terminal,
    )


class FakeApps:
    """A desktop with three made-up programs, which records each action."""

    def __init__(self):
        self.programs_listed = [SETTINGS, TERMINAL, EDITOR]
        self.window_in_front = True
        self.actions = []

    def programs(self):
        return self.programs_listed

    def items(self, program):
        self.actions.append(("read", program.name))
        if program == TERMINAL:
            return [settings_item(1, "entry", "Find", is_in_terminal=True)]
        return [
            settings_item(1, "list item", "Made-up page"),
            settings_item(2, "push button", "Apply"),
            settings_item(3, "entry", "Search"),
            settings_item(4, "password", "Password"),
            settings_item(5, "tree item", "Made-up group", can_press=False),
        ]

    def press(self, item):
        self.actions.append(("press", item.name))
        return "Made-up Settings"

    def focus(self, item):
        self.actions.append(("focus", item.name))
        return self.window_in_front


@pytest.fixture
def apps(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    fake_apps = FakeApps()
    monkeypatch.setattr(app_command, "apps_of_this_system", lambda: fake_apps)
    return fake_apps


@pytest.fixture
def desktop(monkeypatch):
    fake_desktop = FakeDesktop()
    monkeypatch.setattr(app_command, "desktop_of_this_system", lambda: fake_desktop)
    return fake_desktop


def test_list_prints_each_program_with_its_windows(apps, capsys):
    assert main(["app", "list"]) == 0

    assert capsys.readouterr().out.splitlines() == [
        "made-up settings: Made-up Settings",
        "made-up terminal: ~ : made-up shell",
        "made-up editor: notes.txt - Made-up Editor",
    ]


def test_a_part_of_the_name_finds_the_program(apps, capsys):
    assert main(["app", "read", "SETTINGS", "apply"]) == 0

    assert apps.actions == [("read", "made-up settings")]
    assert capsys.readouterr().out == "2 push button: Apply\n"


def test_a_part_of_a_window_title_finds_the_program(apps):
    assert main(["app", "read", "notes.txt"]) == 0

    assert apps.actions == [("read", "made-up editor")]


def test_a_name_that_fits_several_programs_presses_nothing(apps, capsys):
    assert main(["app", "read", "made-up"]) == 1

    error = capsys.readouterr().err
    assert "fits several programs" in error
    assert "made-up settings: Made-up Settings" in error
    assert apps.actions == []


def test_an_unknown_program_points_to_the_screen(apps, capsys):
    assert main(["app", "read", "nothing"]) == 1

    expected = "I cannot read a program with the name nothing. Use the screen.\n"
    assert capsys.readouterr().err == expected


def test_an_item_without_a_press_is_marked_and_not_pressed(apps, capsys):
    main(["app", "read", "settings", "group"])

    assert capsys.readouterr().out == "5 tree item: Made-up group (no press)\n"
    assert main(["app", "press", "5"]) == 1
    assert ("press", "Made-up group") not in apps.actions


def test_press_uses_the_number_of_the_last_read(apps, capsys):
    main(["app", "read", "settings"])
    capsys.readouterr()

    assert main(["app", "press", "2"]) == 0

    assert apps.actions[-1] == ("press", "Apply")
    assert capsys.readouterr().out == "Made-up Settings\n"


def test_type_focuses_the_field_and_writes_the_text(apps, desktop):
    main(["app", "read", "settings"])

    assert main(["app", "type", "3", "made-up", "word"]) == 0

    assert apps.actions[-1] == ("focus", "Search")
    assert desktop.actions == [("paste", "made-up word", ["ctrl", "v"])]


def test_type_refuses_a_password_field(apps, desktop, capsys):
    main(["app", "read", "settings"])

    assert main(["app", "type", "4", "made-up"]) == 1

    assert "Jarvia types no password. The owner types it." in capsys.readouterr().err
    assert apps.actions == [("read", "made-up settings")]
    assert desktop.actions == []


def test_type_refuses_a_terminal(apps, desktop, capsys):
    main(["app", "read", "terminal"])

    assert main(["app", "type", "1", "made-up"]) == 1

    assert capsys.readouterr().err == "Use jarvia screen type --terminal for a terminal.\n"
    assert apps.actions == [("read", "made-up terminal")]
    assert desktop.actions == []


def test_type_writes_nothing_when_the_program_is_not_in_front(apps, desktop, capsys):
    apps.window_in_front = False
    main(["app", "read", "settings"])

    assert main(["app", "type", "3", "made-up"]) == 1

    assert "The program is not in front." in capsys.readouterr().err
    assert desktop.actions == []


def test_every_action_is_refused_after_stop(apps, desktop, capsys):
    main(["app", "read", "settings"])
    main(["screen", "stop"])
    apps.actions.clear()
    capsys.readouterr()

    for action in [["list"], ["read", "settings"], ["press", "2"], ["type", "3", "a"]]:
        assert main(["app", *action]) == 1

    assert capsys.readouterr().err.count("The owner stopped the screen work.") == 4
    assert apps.actions == []
    assert desktop.actions == []


def test_the_saved_items_are_readable_only_by_the_owner(apps, tmp_path):
    main(["app", "read", "settings"])

    mode = (tmp_path / "screen" / "app-items.json").stat().st_mode
    assert stat.S_IMODE(mode) == 0o600


def test_browser_items_and_app_items_do_not_mix(apps, monkeypatch, capsys):
    class OnePageBrowser:
        def items(self):
            return [PageItem(1, "link", "Made-up link", (0, 0, 1, 0), "Made-up page")]

    monkeypatch.setattr(browser_command, "browser_of_this_system", OnePageBrowser)
    main(["app", "read", "settings"])
    main(["browser", "read"])
    capsys.readouterr()

    assert main(["app", "press", "2"]) == 0

    assert apps.actions[-1] == ("press", "Apply")

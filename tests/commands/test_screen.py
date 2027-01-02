import pytest

from fakes import FakeDesktop
from jarvia.cli import main
from jarvia.commands import screen
from jarvia.screen_control import DesktopPoint, PointerButton, ScreenError


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    fake_desktop = FakeDesktop()
    monkeypatch.setattr(screen, "desktop_of_this_system", lambda: fake_desktop)
    return fake_desktop


def test_screen_look_prints_one_line_for_each_picture(desktop, tmp_path, capsys):
    assert main(["screen", "look"]) == 0

    assert capsys.readouterr().out.splitlines() == [
        f"screen 1: {tmp_path}/screen/screen-1.png (1280 x 720)",
        f"screen 2: {tmp_path}/screen/screen-2.png (1280 x 720)",
    ]


def test_screen_look_with_a_number_prints_only_that_screen(desktop, capsys):
    assert main(["screen", "look", "2"]) == 0

    assert capsys.readouterr().out.startswith("screen 2: ")


@pytest.mark.parametrize(
    ("action", "button", "times"),
    [
        ("click", PointerButton.LEFT, 1),
        ("double-click", PointerButton.LEFT, 2),
        ("right-click", PointerButton.RIGHT, 1),
        ("middle-click", PointerButton.MIDDLE, 1),
    ],
)
def test_each_clicking_action_presses_its_button(desktop, capsys, action, button, times):
    assert main(["screen", action, "1", "100", "200"]) == 0

    assert capsys.readouterr().out == ""
    assert desktop.actions == [("click", DesktopPoint(150, 300), button, times)]


def test_screen_scroll_up_takes_a_negative_number(desktop):
    assert main(["screen", "scroll", "1", "100", "200", "-3"]) == 0

    assert desktop.actions == [("scroll", DesktopPoint(150, 300), -3)]


def test_screen_key_presses_the_keys(desktop):
    assert main(["screen", "key", "ctrl+l"]) == 0

    assert desktop.actions == [("keys", ["ctrl", "l"])]


def test_screen_type_joins_the_words(desktop):
    assert main(["screen", "type", "hello", "there"]) == 0

    assert desktop.actions == [("paste", "hello there", ["ctrl", "v"])]


def test_screen_type_into_a_terminal(desktop):
    assert main(["screen", "type", "--terminal", "ls"]) == 0

    assert desktop.actions == [("paste", "ls", ["ctrl", "shift", "v"])]


def test_screen_type_refuses_a_shortened_terminal_option(desktop):
    # The guard looks for the full word --terminal, so no shorter spelling may set it.
    with pytest.raises(SystemExit):
        main(["screen", "type", "--term", "ls"])

    assert desktop.actions == []


def test_a_point_outside_the_picture_fails_with_one_line(desktop, capsys):
    assert main(["screen", "click", "1", "5000", "5"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count("\n") == 1
    assert desktop.actions == []


def test_a_system_without_screen_control_fails_with_one_line(monkeypatch, tmp_path, capsys):
    def no_desktop():
        raise ScreenError("Jarvia cannot see or use the screen on this system yet.")

    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    monkeypatch.setattr(screen, "desktop_of_this_system", no_desktop)

    assert main(["screen", "look"]) == 1

    assert capsys.readouterr().err == "Jarvia cannot see or use the screen on this system yet.\n"


def test_after_stop_every_action_is_refused_and_nothing_happens(desktop, capsys):
    assert main(["screen", "stop"]) == 0

    assert main(["screen", "click", "1", "100", "200"]) == 1
    assert main(["screen", "type", "hello"]) == 1
    assert main(["screen", "look"]) == 1

    assert capsys.readouterr().err.count("The owner stopped the screen work.") == 3
    assert desktop.actions == []


def test_start_lets_the_actions_through_again(desktop):
    main(["screen", "stop"])

    assert main(["screen", "start"]) == 0
    assert main(["screen", "key", "enter"]) == 0

    assert desktop.actions == [("keys", ["enter"])]


def test_stop_needs_no_screen_control_on_this_system(monkeypatch, tmp_path):
    def no_desktop():
        raise ScreenError("Not on this system.")

    monkeypatch.setenv("JARVIA_HOME", str(tmp_path))
    monkeypatch.setattr(screen, "desktop_of_this_system", no_desktop)

    assert main(["screen", "stop"]) == 0
    assert main(["screen", "start"]) == 0

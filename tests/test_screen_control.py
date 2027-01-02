import pytest

from fakes import LEFT_SCREEN, RIGHT_SCREEN, FakeDesktop
from jarvia.screen_control import (
    DesktopPoint,
    PicturePoint,
    PointerButton,
    ScreenControl,
    ScreenError,
    key_names_of,
)


@pytest.fixture
def desktop():
    return FakeDesktop()


@pytest.fixture
def control(desktop):
    return ScreenControl(desktop)


def test_look_without_a_number_saves_a_picture_of_each_screen(control, desktop, tmp_path):
    looks = control.look(tmp_path / "screen")

    assert [look.screen_number for look in looks] == [1, 2]
    assert [look.picture_file.name for look in looks] == ["screen-1.png", "screen-2.png"]
    assert all(look.picture_file.exists() for look in looks)
    assert desktop.actions == [("picture", LEFT_SCREEN), ("picture", RIGHT_SCREEN)]


def test_look_with_a_number_saves_only_that_screen(control, desktop, tmp_path):
    [look] = control.look(tmp_path, screen_number=2)

    assert look.screen_number == 2
    assert look.picture_height == 720
    assert desktop.actions == [("picture", RIGHT_SCREEN)]


def test_a_click_lands_at_the_place_of_the_desktop_that_the_picture_shows(control, desktop):
    control.click(2, PicturePoint(640, 360), PointerButton.LEFT)

    # The picture is 1280 wide and the screen 2560, so one picture point is two desktop units.
    assert desktop.actions == [("click", DesktopPoint(1920 + 1280, 720), PointerButton.LEFT, 1)]


def test_a_click_on_the_first_screen_keeps_to_that_screen(control, desktop):
    control.click(1, PicturePoint(1279, 719), PointerButton.RIGHT, times=2)

    [(_, point, button, times)] = desktop.actions
    assert point == DesktopPoint(1918, 1078)
    assert button is PointerButton.RIGHT
    assert times == 2


@pytest.mark.parametrize(
    "point", [PicturePoint(1280, 10), PicturePoint(10, 720), PicturePoint(-1, 5)]
)
def test_a_point_outside_the_picture_is_refused_and_nothing_is_clicked(control, desktop, point):
    with pytest.raises(ScreenError, match="outside the picture"):
        control.click(1, point, PointerButton.LEFT)

    assert desktop.actions == []


@pytest.mark.parametrize("screen_number", [0, 3])
def test_a_screen_that_does_not_exist_is_refused(control, desktop, tmp_path, screen_number):
    with pytest.raises(ScreenError, match="numbers 1 to 2"):
        control.click(screen_number, PicturePoint(5, 5), PointerButton.LEFT)
    with pytest.raises(ScreenError, match="numbers 1 to 2"):
        control.look(tmp_path, screen_number)

    assert desktop.actions == []


def test_scroll_turns_the_wheel_at_the_point(control, desktop):
    control.scroll(1, PicturePoint(100, 200), -3)

    assert desktop.actions == [("scroll", DesktopPoint(150, 300), -3)]


@pytest.mark.parametrize("notches", [0, 31, -31])
def test_scroll_refuses_nothing_and_too_much(control, desktop, notches):
    with pytest.raises(ScreenError, match="1 to 30"):
        control.scroll(1, PicturePoint(100, 200), notches)

    assert desktop.actions == []


def test_press_hands_over_the_keys_in_their_order(control, desktop):
    control.press("Ctrl+Shift+T")

    assert desktop.actions == [("keys", ["ctrl", "shift", "t"])]


def test_an_unknown_key_is_refused_and_named():
    with pytest.raises(ScreenError, match='Unknown key "hyper"'):
        key_names_of("ctrl+hyper")


def test_type_pastes_with_ctrl_v(control, desktop):
    control.type_text("Grüße", into_terminal=False)

    assert desktop.actions == [("paste", "Grüße", ["ctrl", "v"])]


def test_type_into_a_terminal_pastes_with_ctrl_shift_v(control, desktop):
    control.type_text("ls", into_terminal=True)

    assert desktop.actions == [("paste", "ls", ["ctrl", "shift", "v"])]


def test_type_refuses_an_empty_text(control, desktop):
    with pytest.raises(ScreenError, match="no text"):
        control.type_text("", into_terminal=False)

    assert desktop.actions == []

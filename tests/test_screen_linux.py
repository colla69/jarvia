import pytest

from jarvia.screen_control import ScreenArea, ScreenError
from jarvia.screen_linux import screens_from_left_to_right


def test_the_screens_are_counted_from_left_to_right():
    screens = screens_from_left_to_right([(1920, 0, 2560, 1440), (0, 0, 1920, 1080)])

    assert screens == [ScreenArea(0, 0, 1920, 1080), ScreenArea(1920, 0, 2560, 1440)]


def test_two_outputs_that_show_the_same_area_are_one_screen():
    screens = screens_from_left_to_right(
        [(0, 0, 1920, 1080), (1920, 0, 1920, 1080), (1920, 0, 1920, 1080)]
    )

    assert len(screens) == 2


def test_a_screen_left_of_the_main_one_starts_at_the_corner_of_the_desktop():
    screens = screens_from_left_to_right([(0, 0, 1920, 1080), (-1280, 56, 1280, 1024)])

    assert screens == [ScreenArea(0, 56, 1280, 1024), ScreenArea(1280, 0, 1920, 1080)]


def test_a_desktop_without_a_screen_is_an_error():
    with pytest.raises(ScreenError):
        screens_from_left_to_right([])

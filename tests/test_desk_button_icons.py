import pytest

# Also skip when Qt is installed but cannot load, for example without libEGL on Linux.
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from jarvia.desk.button_icons import BUTTON_ICON_SIZE, ButtonIcon, button_icon  # noqa: E402


@pytest.fixture(scope="module")
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def icon_image(icon):
    return button_icon(icon).pixmap(BUTTON_ICON_SIZE, BUTTON_ICON_SIZE).toImage()


def has_a_painted_pixel(image):
    for x in range(image.width()):
        for y in range(image.height()):
            if image.pixelColor(x, y).alpha() > 0:
                return True
    return False


@pytest.mark.parametrize("icon", list(ButtonIcon))
def test_each_button_icon_is_not_empty(application, icon):
    assert has_a_painted_pixel(icon_image(icon))


def test_a_muted_icon_differs_from_the_icon_that_is_not_muted(application):
    assert icon_image(ButtonIcon.VOICE_MUTED) != icon_image(ButtonIcon.VOICE)
    assert icon_image(ButtonIcon.MICROPHONE_MUTED) != icon_image(ButtonIcon.MICROPHONE)


def test_the_delete_icon_is_painted_and_differs_from_the_other_icons(application):
    delete_image = icon_image(ButtonIcon.DELETE_THREAD)

    assert has_a_painted_pixel(delete_image)
    for other_icon in ButtonIcon:
        if other_icon != ButtonIcon.DELETE_THREAD:
            assert delete_image != icon_image(other_icon)

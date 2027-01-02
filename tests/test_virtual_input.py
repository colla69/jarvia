import struct

from jarvia.screen_control import KEY_NAMES
from jarvia.virtual_input import KEY_CODES, device_description, pointer_description, report_bytes

SIZE_OF_ONE_EVENT = struct.calcsize("llHHi")


def test_every_key_that_the_helper_may_name_has_a_code():
    assert set(KEY_CODES) == KEY_NAMES


def test_no_two_keys_share_a_code():
    assert len(set(KEY_CODES.values())) == len(KEY_CODES)


def test_the_letters_sit_where_a_us_keyboard_has_them():
    assert (KEY_CODES["q"], KEY_CODES["a"], KEY_CODES["z"], KEY_CODES["v"]) == (16, 30, 44, 47)


def test_a_report_holds_its_events_and_the_closing_event():
    events = struct.iter_unpack("llHHi", report_bytes([(3, 0, 2420), (3, 1, 600)]))

    assert [event[2:] for event in events] == [(3, 0, 2420), (3, 1, 600), (0, 0, 0)]


def test_the_pointer_reaches_from_the_first_to_the_last_point_of_the_desktop():
    description = pointer_description(desktop_width=3840, desktop_height=1080)

    name, *_ = struct.unpack_from("80s", description)
    largest_x, largest_y = struct.unpack_from("2i", description, offset=80 + 4 * 2 + 4)
    assert name.rstrip(b"\0") == b"Jarvia pointer"
    assert (largest_x, largest_y) == (3839, 1079)


def test_a_description_has_the_size_that_the_kernel_expects():
    size_of_uinput_user_dev = 80 + 4 * 2 + 4 + 4 * 64 * 4

    assert len(device_description("a device", largest_x=0, largest_y=0)) == size_of_uinput_user_dev

import pytest

from jarvia.desk import style
from jarvia.desk.orb_motion import LARGEST_RING_SCALE, SMALLEST_RING_SCALE, orb_look
from jarvia.desk.state import DeskState


@pytest.mark.parametrize(
    ("state", "colour"),
    [
        (DeskState.IDLE, style.ORB_RESTING),
        (DeskState.UNREAD, style.ORB_RESTING),
        (DeskState.LISTENING, style.ORB_LISTENING),
        (DeskState.THINKING, style.ORB_THINKING),
        (DeskState.SPEAKING, style.ORB_SPEAKING),
        (DeskState.FAILED, style.ORB_FAILED),
    ],
)
def test_each_state_gives_its_colour(state, colour):
    assert orb_look(state, 0.0, 0.0).colour == colour


def test_the_listening_ring_grows_with_the_level():
    quiet = orb_look(DeskState.LISTENING, 0.0, 0.0)
    middle = orb_look(DeskState.LISTENING, 0.5, 0.0)
    loud = orb_look(DeskState.LISTENING, 1.0, 0.0)

    assert quiet.ring_scale == SMALLEST_RING_SCALE
    assert quiet.ring_scale < middle.ring_scale < loud.ring_scale
    assert loud.ring_scale == LARGEST_RING_SCALE


@pytest.mark.parametrize("state", [DeskState.IDLE, DeskState.UNREAD, DeskState.FAILED])
def test_a_resting_state_does_not_move(state):
    early = orb_look(state, 1.0, 0.0)
    later = orb_look(state, 1.0, 0.37)

    assert not early.is_moving
    assert early == later


def test_the_thinking_ring_turns_as_time_goes_on():
    early = orb_look(DeskState.THINKING, 0.0, 0.0)
    later = orb_look(DeskState.THINKING, 0.0, 1.0)

    assert early.is_moving
    assert early.ring_is_dashed
    assert later.turn_degrees > early.turn_degrees


def test_the_speaking_ring_pulses_within_its_bounds():
    scales = [orb_look(DeskState.SPEAKING, 0.0, step / 100).ring_scale for step in range(100)]

    assert min(scales) == pytest.approx(SMALLEST_RING_SCALE, abs=0.01)
    assert max(scales) == pytest.approx(LARGEST_RING_SCALE, abs=0.01)


def test_the_resting_orb_is_dimmer_than_the_listening_one():
    resting = orb_look(DeskState.IDLE, 0.0, 0.0)
    listening = orb_look(DeskState.LISTENING, 0.0, 0.0)

    assert resting.brightness < listening.brightness

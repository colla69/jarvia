"""How the orb looks in each state at a moment, in plain Python without Qt."""

import math
from dataclasses import dataclass

from jarvia.desk import style
from jarvia.desk.state import DeskState

SMALLEST_RING_SCALE = 0.8
LARGEST_RING_SCALE = 1.3
RESTING_RING_SCALE = 1.0
DIM_BRIGHTNESS = 0.45
FULL_BRIGHTNESS = 1.0
THINKING_DEGREES_PER_SECOND = 40
SPEAKING_PULSES_PER_SECOND = 2


@dataclass(frozen=True)
class OrbLook:
    """What the orb paints. `ring_scale` is the size of the ring against the orb."""

    colour: str
    ring_scale: float
    turn_degrees: float
    is_moving: bool
    brightness: float = FULL_BRIGHTNESS
    ring_is_dashed: bool = False


def orb_look(state: DeskState, level: float, seconds: float) -> OrbLook:
    """The look of the orb in `state`, with the microphone at `level` from 0.0 to 1.0.

    `seconds` is any clock that runs on; only its change moves the orb.

    Example:
        orb_look(DeskState.LISTENING, 0.5, 12.3).ring_scale  # 1.05
    """
    if state == DeskState.LISTENING:
        return OrbLook(
            colour=style.ORB_LISTENING,
            ring_scale=_scale_between_smallest_and_largest(min(max(level, 0.0), 1.0)),
            turn_degrees=0.0,
            is_moving=True,
        )
    if state == DeskState.THINKING:
        return OrbLook(
            colour=style.ORB_THINKING,
            ring_scale=RESTING_RING_SCALE,
            turn_degrees=(seconds * THINKING_DEGREES_PER_SECOND) % 360,
            is_moving=True,
            ring_is_dashed=True,
        )
    if state == DeskState.SPEAKING:
        wave = math.sin(2 * math.pi * SPEAKING_PULSES_PER_SECOND * seconds)
        return OrbLook(
            colour=style.ORB_SPEAKING,
            ring_scale=_scale_between_smallest_and_largest((wave + 1) / 2),
            turn_degrees=0.0,
            is_moving=True,
        )
    if state == DeskState.FAILED:
        return OrbLook(
            colour=style.ORB_FAILED,
            ring_scale=RESTING_RING_SCALE,
            turn_degrees=0.0,
            is_moving=False,
        )
    return OrbLook(
        colour=style.ORB_RESTING,
        ring_scale=RESTING_RING_SCALE,
        turn_degrees=0.0,
        is_moving=False,
        brightness=DIM_BRIGHTNESS,
    )


def _scale_between_smallest_and_largest(share: float) -> float:
    return SMALLEST_RING_SCALE + share * (LARGEST_RING_SCALE - SMALLEST_RING_SCALE)

"""What `jarvia.cli` hands to each command, so that a test can hand over something else."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from jarvia.config import Config
from jarvia.ports import Brain


class ClosableBrain(Brain, Protocol):
    def close(self) -> None: ...


BrainFactory = Callable[[Config], ClosableBrain]


@dataclass(frozen=True)
class Dependencies:
    create_brain: BrainFactory

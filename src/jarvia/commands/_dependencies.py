"""What `jarvia.cli` hands to each command, so that a test can hand over something else."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvia.config import Config
from jarvia.ports import Brain


class ClosableBrain(Brain, Protocol):
    def close(self) -> None: ...


# The second argument is the file that names the session to continue, or None for a new one.
BrainFactory = Callable[[Config, Path | None], ClosableBrain]


@dataclass(frozen=True)
class Dependencies:
    create_brain: BrainFactory

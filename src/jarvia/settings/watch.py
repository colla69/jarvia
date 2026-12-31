"""The `[watch]` section: the GitHub repositories that Jarvia watches."""

import json
import re
from dataclasses import dataclass

from jarvia.github_watch import DEFAULT_EVERY_SECONDS, DEFAULT_LABELS
from jarvia.settings._checks import (
    ConfigError,
    non_empty_texts,
    number_of_at_least,
    reject_unknown_keys,
)

SECTION = "watch"
EXAMPLE = f"""\
[watch]
# The GitHub repositories to watch, such as ["owner/name"]. Without one, Jarvia watches nothing.
repositories = []
# Jarvia says when an issue or a pull request gets one of these labels.
labels = {json.dumps(DEFAULT_LABELS)}
# The seconds between two looks at GitHub, 30 or more.
every_seconds = {DEFAULT_EVERY_SECONDS}
"""

# Asking GitHub more often would use up the owner's rate limit.
SHORTEST_WATCH_INTERVAL_SECONDS = 30


@dataclass(frozen=True)
class WatchConfig:
    repositories: tuple[str, ...]
    labels: tuple[str, ...]
    every_seconds: float


def from_table(table: dict) -> WatchConfig:
    reject_unknown_keys(
        table, known_keys={"repositories", "labels", "every_seconds"}, prefix="watch."
    )
    return WatchConfig(
        repositories=_watch_repositories(table.get("repositories", [])),
        labels=non_empty_texts(table.get("labels", list(DEFAULT_LABELS)), key="watch.labels"),
        every_seconds=number_of_at_least(
            SHORTEST_WATCH_INTERVAL_SECONDS,
            table.get("every_seconds", DEFAULT_EVERY_SECONDS),
            key="watch.every_seconds",
        ),
    )


def _watch_repositories(setting: object) -> tuple[str, ...]:
    if not isinstance(setting, list) or not all(
        isinstance(name, str) and re.fullmatch(r"[\w.-]+/[\w.-]+", name) for name in setting
    ):
        raise ConfigError('watch.repositories must be a list of texts such as "owner/name"')
    return tuple(setting)

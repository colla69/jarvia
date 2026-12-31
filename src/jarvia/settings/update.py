"""The `[update]` section: where the installed copy of Jarvia gets its new versions, and when."""

from dataclasses import dataclass

from jarvia.settings._checks import (
    ConfigError,
    non_empty_text,
    number_of_at_least,
    reject_unknown_keys,
)

SECTION = "update"

DEFAULT_REPOSITORY = "https://github.com/colla69/jarvia.git"
DEFAULT_BRANCH = "dev"
DEFAULT_CHECK_EVERY_MINUTES = 15
FEWEST_MINUTES_BETWEEN_CHECKS = 5

EXAMPLE = f"""\
[update]
# The git repository that the installed Jarvia gets its updates from. It needs no login.
repository = "{DEFAULT_REPOSITORY}"
# The branch to follow.
branch = "{DEFAULT_BRANCH}"
# Whether the installed copy updates itself while it runs as the service.
automatic = true
# How often it looks for a new version, {FEWEST_MINUTES_BETWEEN_CHECKS} or more.
check_every_minutes = {DEFAULT_CHECK_EVERY_MINUTES}
"""


@dataclass(frozen=True)
class UpdateConfig:
    repository: str
    branch: str
    automatic: bool = True
    check_every_minutes: float = DEFAULT_CHECK_EVERY_MINUTES


def from_table(table: dict) -> UpdateConfig:
    reject_unknown_keys(
        table,
        known_keys={"repository", "branch", "automatic", "check_every_minutes"},
        prefix="update.",
    )
    return UpdateConfig(
        repository=non_empty_text(
            table.get("repository", DEFAULT_REPOSITORY), key="update.repository"
        ),
        branch=non_empty_text(table.get("branch", DEFAULT_BRANCH), key="update.branch"),
        automatic=_true_or_false(table.get("automatic", True), key="update.automatic"),
        check_every_minutes=number_of_at_least(
            FEWEST_MINUTES_BETWEEN_CHECKS,
            table.get("check_every_minutes", DEFAULT_CHECK_EVERY_MINUTES),
            key="update.check_every_minutes",
        ),
    )


def _true_or_false(setting: object, key: str) -> bool:
    if not isinstance(setting, bool):
        raise ConfigError(f"{key} must be true or false")
    return setting

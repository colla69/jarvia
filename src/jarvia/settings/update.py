"""The `[update]` section: where the installed copy of Jarvia gets its new versions."""

from dataclasses import dataclass

from jarvia.settings._checks import non_empty_text, reject_unknown_keys

SECTION = "update"

DEFAULT_REPOSITORY = "https://github.com/colla69/jarvia.git"
DEFAULT_BRANCH = "dev"

EXAMPLE = f"""\
[update]
# The git repository that the installed Jarvia gets its updates from. It needs no login.
repository = "{DEFAULT_REPOSITORY}"
# The branch to follow.
branch = "{DEFAULT_BRANCH}"
"""


@dataclass(frozen=True)
class UpdateConfig:
    repository: str
    branch: str


def from_table(table: dict) -> UpdateConfig:
    reject_unknown_keys(table, known_keys={"repository", "branch"}, prefix="update.")
    return UpdateConfig(
        repository=non_empty_text(
            table.get("repository", DEFAULT_REPOSITORY), key="update.repository"
        ),
        branch=non_empty_text(table.get("branch", DEFAULT_BRANCH), key="update.branch"),
    )

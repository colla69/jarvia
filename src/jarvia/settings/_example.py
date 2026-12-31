"""The example config, built from the `EXAMPLE` of each settings module."""

import re
from types import ModuleType

from jarvia import settings
from jarvia.discovery import public_modules


def settings_modules() -> list[ModuleType]:
    modules = public_modules(settings, required_names=("SECTION", "EXAMPLE", "from_table"))
    # The sort keeps the alphabetical order of all modules after the first one.
    return sorted(modules.values(), key=lambda module: module.SECTION != settings.FIRST_SECTION)


def example_config() -> str:
    """Every setting of every section, with its default."""
    return "\n".join(module.EXAMPLE for module in settings_modules())


def commented_example_config() -> str:
    """The same with a `#` right in front of each setting, so that it changes nothing."""
    # Only a line with a setting begins with a letter. The others begin with `#` or `[`.
    return re.sub(r"^(?=\w)", "#", example_config(), flags=re.MULTILINE)

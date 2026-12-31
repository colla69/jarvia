"""Finds the modules of a package, so that a new module needs no entry in a list."""

import importlib
import pkgutil
from collections.abc import Iterable
from types import ModuleType


class IncompleteModule(Exception):
    """A module lacks something that every module of its package must have."""


def public_modules(package: ModuleType, required_names: Iterable[str]) -> dict[str, ModuleType]:
    """Import the modules of the package whose name does not start with `_`.

    The keys are the names of the modules inside the package, in alphabetical order.
    """
    names = sorted(
        module.name
        for module in pkgutil.iter_modules(package.__path__)
        if not module.name.startswith("_")
    )
    modules = {name: importlib.import_module(f"{package.__name__}.{name}") for name in names}
    for module in modules.values():
        _require_names(module, required_names)
    return modules


def _require_names(module: ModuleType, required_names: Iterable[str]) -> None:
    missing_names = [name for name in required_names if not hasattr(module, name)]
    if missing_names:
        raise IncompleteModule(f"{module.__name__} must define {', '.join(missing_names)}")

"""`jarvia selfcheck`: says whether this Jarvia is complete, before an update switches to it."""

import argparse
import importlib
import json
import pkgutil
import sys
import tomllib
from importlib import resources

import jarvia
from jarvia import commands
from jarvia.abilities import plugin_folder
from jarvia.commands import EXIT_OK
from jarvia.commands._dependencies import Dependencies
from jarvia.discovery import public_modules
from jarvia.helper import (
    ALLOWED_ACTIONS_NAME,
    BLOCKED_ACTIONS_NAME,
    CONFIG_NAME,
    GITIGNORE_TEMPLATE_NAME,
)
from jarvia.settings._example import example_config, settings_modules
from jarvia.update.switch import LAUNCHER_TEMPLATE_NAME

EXIT_BROKEN = 1

_TEMPLATE_NAMES = (
    "CLAUDE.md",
    ALLOWED_ACTIONS_NAME,
    BLOCKED_ACTIONS_NAME,
    CONFIG_NAME,
    GITIGNORE_TEMPLATE_NAME,
)


class IncompleteInstallation(Exception):
    """A file that Jarvia needs is missing or empty."""


def register(subcommands: argparse._SubParsersAction) -> None:
    subcommands.add_parser("selfcheck", help="check that this Jarvia is complete")


def run(arguments: argparse.Namespace, dependencies: Dependencies) -> int:
    try:
        _import_every_module()
        _register_every_command()
        _load_every_settings_section()
        _load_plugin()
        _load_templates()
    except Exception as error:
        # Whatever is wrong, this version must not replace one that works.
        print(" ".join(f"{type(error).__name__}: {error}".split()), file=sys.stderr)
        return EXIT_BROKEN
    print("This Jarvia is complete.")
    return EXIT_OK


def _import_every_module() -> None:
    def fail(name: str) -> None:
        raise IncompleteInstallation(f"{name} cannot be imported")

    for module in pkgutil.walk_packages(jarvia.__path__, prefix="jarvia.", onerror=fail):
        importlib.import_module(module.name)


def _register_every_command() -> None:
    subcommands = argparse.ArgumentParser().add_subparsers()
    for name, module in public_modules(commands, required_names=("register", "run")).items():
        module.register(subcommands)
        if name not in subcommands.choices:
            raise IncompleteInstallation(f"{module.__name__} does not register its command")


def _load_every_settings_section() -> None:
    tables = tomllib.loads(example_config())
    for module in settings_modules():
        module.from_table(tables[module.SECTION])


def _load_plugin() -> None:
    folder = plugin_folder()
    json.loads((folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    skill_folders = [entry for entry in (folder / "skills").iterdir() if entry.is_dir()]
    if not skill_folders:
        raise IncompleteInstallation("the plugin has no skills")
    for skill_folder in skill_folders:
        _require_text(skill_folder / "SKILL.md")


def _load_templates() -> None:
    package = resources.files("jarvia")
    for name in _TEMPLATE_NAMES:
        _require_text(package / "helper_template" / name)
    _require_text(package / "update" / LAUNCHER_TEMPLATE_NAME)


def _require_text(file: resources.abc.Traversable) -> None:
    if not file.read_text(encoding="utf-8").strip():
        raise IncompleteInstallation(f"{file} is empty")

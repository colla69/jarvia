"""What each command does before it uses the settings."""

import sys
from pathlib import Path

from jarvia.config import Config, default_config_path, load_config
from jarvia.helper import ensure_helper_folder, helper_folder


def load_settings(chosen_config_path: Path | None = None) -> Config:
    """Make sure that the helper folder exists, then load the settings from it.

    The path from `--config` wins over the file in the helper folder. Raise `HelperError` or
    `ConfigError`.
    """
    folder = helper_folder()
    if ensure_helper_folder(folder):
        print(f"Created the helper folder {folder}.", file=sys.stderr)
    return load_config(chosen_config_path or default_config_path())

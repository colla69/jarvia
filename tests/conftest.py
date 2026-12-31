import os
import sys
from pathlib import Path

import pytest

# Qt draws nothing on a screen in a test. This must be set before Qt is imported.
os.environ["QT_QPA_PLATFORM"] = "offscreen"

FAKE_CLAUDE_SCRIPT = Path(__file__).parent / "fixtures" / "fake_claude.py"


@pytest.fixture(scope="session")
def fake_claude(tmp_path_factory):
    """A command that runs the fake with the Python of this test run, on any system."""
    command = tmp_path_factory.mktemp("bin") / "claude"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLAUDE_SCRIPT}" "$@"\n')
    command.chmod(0o755)
    return str(command)

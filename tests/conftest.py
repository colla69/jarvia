import sys
from pathlib import Path

import pytest

FAKE_CLAUDE_SCRIPT = Path(__file__).parent / "fixtures" / "fake_claude.py"


@pytest.fixture(scope="session")
def fake_claude(tmp_path_factory):
    """A command that runs the fake with the Python of this test run, on any system."""
    command = tmp_path_factory.mktemp("bin") / "claude"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLAUDE_SCRIPT}" "$@"\n')
    command.chmod(0o755)
    return str(command)

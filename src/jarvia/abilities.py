"""Finds the plugin that gives every helper session its abilities.

The layout of a plugin is described at https://code.claude.com/docs/en/plugins-reference.
"""

import re
from importlib import resources
from pathlib import Path

# A closing fence has at least as many backticks as the opening one, so a longer block can show
# a shorter one as an example. A block without a closing fence goes on to the end of the file.
_FENCED_BLOCK = re.compile(
    r"^[ \t]*(?P<fence>`{3,})(?P<language>[^`\n]*)\n"
    r"(?P<content>.*?)"
    r"(?:^[ \t]*(?P=fence)`*[ \t]*$|\Z)",
    re.DOTALL | re.MULTILINE,
)


def plugin_folder() -> Path:
    """The folder to hand to `claude --plugin-dir`."""
    return Path(str(resources.files("jarvia") / "plugin"))


def commands_in_skill(skill_file: Path) -> list[str]:
    """The commands that a skill uses: each line of its fenced `bash` blocks."""
    skill_text = skill_file.read_text(encoding="utf-8")
    return [
        line.strip()
        for block in _FENCED_BLOCK.finditer(skill_text)
        if block["language"].strip() == "bash"
        for line in block["content"].splitlines()
        if line.strip()
    ]

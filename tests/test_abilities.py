import json
import tomllib
from pathlib import Path

import pytest

from jarvia import __version__
from jarvia.abilities import commands_in_skill, plugin_folder
from jarvia.guard import _read_allowed_actions, decide
from jarvia.helper import ensure_helper_folder

SKILL_FILES = sorted(plugin_folder().glob("skills/*/SKILL.md"))


def skill_name(skill_file):
    return skill_file.parent.name


def test_the_plugin_folder_holds_the_skills():
    assert plugin_folder().is_dir()
    expected_names = {
        "sessions",
        "status",
        "routines",
        "survey",
        "desktop-linux",
        "desktop-macos",
    }
    assert expected_names <= set(map(skill_name, SKILL_FILES))


def test_the_plugin_describes_itself_with_the_version_of_the_package():
    manifest = json.loads((plugin_folder() / ".claude-plugin" / "plugin.json").read_text())

    assert manifest["name"] == "jarvia"
    assert manifest["version"] == __version__
    assert manifest["description"]
    assert "\n" not in manifest["description"]


@pytest.mark.parametrize("folder_name", ["plugin", "helper_template"])
def test_an_installed_jarvia_holds_every_file_of_the_folder(folder_name):
    """The tests run from the source, so only this one notices a file that the package lacks."""
    project_folder = Path(__file__).parent.parent
    project = tomllib.loads((project_folder / "pyproject.toml").read_text())
    package_folder = project_folder / "src" / "jarvia"
    packaged_paths = {
        path
        for pattern in project["tool"]["setuptools"]["package-data"]["jarvia"]
        for path in package_folder.glob(pattern)
    }

    files = {path for path in (package_folder / folder_name).rglob("*") if path.is_file()}
    assert files
    assert files <= packaged_paths


@pytest.mark.parametrize("skill_file", SKILL_FILES, ids=skill_name)
def test_each_skill_has_a_name_and_a_description(skill_file):
    opening, front_matter, body = skill_file.read_text().split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in front_matter.splitlines())

    assert opening == ""
    assert fields["name"] == skill_name(skill_file)
    assert fields["description"]
    # In YAML, a second colon with a space makes the front matter invalid, and Claude Code then
    # loads the skill without its description.
    assert ": " not in fields["description"]
    assert body.strip()


def test_the_commands_of_a_skill_are_the_lines_of_its_bash_blocks(tmp_path):
    skill_file = tmp_path / "SKILL.md"
    skill_file.write_text(
        "Run `not this`.\n\n"
        "```bash\nls routines\n\ndate +%F\n```\n\n"
        "```text\nnot this either\n```\n\n"
        "1. A step:\n\n   ```bash\n   wpctl status\n   ```\n\n"
        "````markdown\n```bash\nonly an example\n```\n````\n\n"
        "```bash\nnever closed\n"
    )

    assert commands_in_skill(skill_file) == [
        "ls routines",
        "date +%F",
        "wpctl status",
        "never closed",
    ]


def test_a_skill_without_a_bash_block_has_no_commands(tmp_path):
    skill_file = tmp_path / "SKILL.md"
    skill_file.write_text("Call the `ListAgents` tool.\n")

    assert commands_in_skill(skill_file) == []


@pytest.mark.parametrize("skill_file", SKILL_FILES, ids=skill_name)
def test_a_new_helper_may_run_every_command_of_a_skill(skill_file, tmp_path, monkeypatch):
    """A skill may be for one system only, so one of the two helpers must allow all of it."""
    refused_commands_by_system = {}
    for system in ["Linux", "Darwin"]:
        monkeypatch.setattr("jarvia.helper.platform.system", lambda system=system: system)
        helper_folder = tmp_path / system
        ensure_helper_folder(helper_folder)
        allowed_actions = _read_allowed_actions(helper_folder)
        refused_commands_by_system[system] = [
            command
            for command in commands_in_skill(skill_file)
            if not decide(
                "Bash", {"command": command}, helper_folder, allowed_actions, helper_folder
            ).is_allowed
        ]

    assert [] in refused_commands_by_system.values(), refused_commands_by_system


def commands_of_the_linux_pack():
    return commands_in_skill(plugin_folder() / "skills" / "desktop-linux" / "SKILL.md")


@pytest.mark.parametrize(
    "beginning",
    [
        "wpctl set-volume @DEFAULT_AUDIO_SINK@ 10%+",
        "wpctl set-volume @DEFAULT_AUDIO_SINK@ 10%-",
        "wpctl set-mute @DEFAULT_AUDIO_SINK@ 1",
        "wpctl set-mute @DEFAULT_AUDIO_SINK@ 0",
        "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 1",
        "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 0",
        "wpctl status",
        "wpctl set-default ",
        "ls /usr/share/applications",
        "gtk-launch ",
        'notify-send "Jarvia" ',
    ],
)
def test_the_linux_pack_holds_each_everyday_ability(beginning):
    assert any(command.startswith(beginning) for command in commands_of_the_linux_pack())


def test_the_linux_pack_never_raises_the_volume_above_100_percent():
    volume_commands = [
        command for command in commands_of_the_linux_pack() if "set-volume" in command
    ]

    assert volume_commands
    assert all(command.endswith(" --limit 1.0") for command in volume_commands)


def commands_of_the_macos_pack():
    return commands_in_skill(plugin_folder() / "skills" / "desktop-macos" / "SKILL.md")


@pytest.mark.parametrize(
    "beginning",
    [
        'osascript -e "output volume of (get volume settings)"',
        'osascript -e "set volume output volume ',
        'osascript -e "set volume output muted true"',
        'osascript -e "set volume output muted false"',
        "system_profiler SPAudioDataType",
        "ls /Applications ",
        'open -a "',
        "osascript -e 'display notification \"",
        "osascript -e 'tell application \"NAME\" to activate'",
    ],
)
def test_the_macos_pack_holds_each_everyday_ability(beginning):
    assert any(command.startswith(beginning) for command in commands_of_the_macos_pack())

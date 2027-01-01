import json
import re
import shlex
import tomllib
from pathlib import Path

import pytest

from jarvia import __version__
from jarvia.abilities import commands_in_skill, plugin_folder
from jarvia.claude_brain import NOT_FOR_SPEECH
from jarvia.cli import main
from jarvia.command_rules import Answer, Rules
from jarvia.guard import judge
from jarvia.helper import ensure_helper_folder
from jarvia.protected_paths import ProtectedPaths
from jarvia.threads import threads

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
        "setup",
        "desktop-linux",
        "desktop-macos",
        "books",
        "own-development",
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
def test_a_new_helper_may_run_every_command_of_a_skill(skill_file, tmp_path):
    helper_folder = tmp_path / "helper"
    ensure_helper_folder(helper_folder)
    rules = Rules.read(ProtectedPaths(helper_folder))

    answers = {
        command: judge("Bash", {"command": command}, rules, helper_folder)
        for command in commands_in_skill(skill_file)
    }

    commands_with_question = {
        command for command, answer in answers.items() if answer is Answer.CONFIRM
    }
    assert Answer.NEVER not in answers.values(), answers
    # Any other question would surprise the owner, because no skill prepares for it.
    assert commands_with_question <= {
        "jarvia session stop NAME",
        "jarvia settings set SECTION.KEY 'VALUE'",
        "jarvia settings set voice.enabled true",
        # Until #107 drops the yes, the guard asks before the helper writes an issue.
        'gh issue create --repo OWNER/NAME --title "TITLE" --body-file new-issue.md'
        " --label agent-ready --label enhancement",
        'gh issue create --repo OWNER/NAME --title "TITLE" --body-file new-issue.md',
        'jarvia settings set watch.repositories \'["REPOSITORY", "OWNER/NAME"]\'',
        'jarvia settings set watch.labels \'["LABEL", "on-dev", "needs-input"]\'',
    }


def own_development_skill_file():
    return plugin_folder() / "skills" / "own-development" / "SKILL.md"


def test_the_own_development_skill_holds_the_form_of_an_issue():
    skill_text = own_development_skill_file().read_text()

    for heading in [
        "## What happens today",
        "## What changes",
        "## Tests",
        "## Done when",
        "## Not part of this issue",
    ]:
        assert heading in skill_text
    assert "agent-ready" in skill_text


def test_the_own_development_skill_keeps_private_things_out():
    skill_text = own_development_skill_file().read_text()
    private_section = skill_text.split("## What never goes into an issue\n")[1].split("\n## ")[0]

    for private_thing in ["machine", "home folder", "log", "token"]:
        assert private_thing in private_section


def test_the_own_development_skill_never_changes_the_installed_copy():
    commands = commands_in_skill(own_development_skill_file())

    assert commands
    assert not [command for command in commands if "install/" in command]


def test_the_setup_skill_asks_only_before_it_changes_a_setting(tmp_path):
    helper_folder = tmp_path / "helper"
    ensure_helper_folder(helper_folder)
    rules = Rules.read(ProtectedPaths(helper_folder))
    skill_file = plugin_folder() / "skills" / "setup" / "SKILL.md"

    answers = {
        command: judge("Bash", {"command": command}, rules, helper_folder)
        for command in commands_in_skill(skill_file)
    }

    assert answers == {
        "jarvia settings list": Answer.FREE,
        "jarvia settings set SECTION.KEY 'VALUE'": Answer.CONFIRM,
        "date +%F": Answer.FREE,
        "jarvia settings set voice.enabled true": Answer.CONFIRM,
    }


def test_the_survey_ends_with_the_optional_features():
    survey = (plugin_folder() / "skills" / "survey" / "SKILL.md").read_text()
    first_start = survey.split("## At the first start\n")[1].split("\n## ")[0]

    assert (
        "\"I can also read your mail and read books to you; say 'set up mail' or "
        "'set up the library' when you want that.\""
    ) in first_start.strip().splitlines()[-1]


def test_the_sessions_skill_holds_the_mark_that_the_brain_knows():
    sessions_skill = (plugin_folder() / "skills" / "sessions" / "SKILL.md").read_text()

    assert NOT_FOR_SPEECH in sessions_skill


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


THREAD_ADDING_SKILLS = ["mail", "sessions"]
# A command in backticks, such as `jarvia thread add mail notice "ONE SENTENCE"`.
THREAD_ADD_COMMAND = re.compile(r"`(jarvia thread add [^`]+)`")


@pytest.mark.parametrize("skill", THREAD_ADDING_SKILLS)
def test_each_skill_that_files_a_line_names_a_thread_command_that_jarvia_accepts(
    skill, tmp_path, monkeypatch
):
    helper_folder = tmp_path / "helper"
    ensure_helper_folder(helper_folder)
    monkeypatch.setenv("JARVIA_HOME", str(helper_folder))
    rules = Rules.read(ProtectedPaths(helper_folder))
    skill_text = (plugin_folder() / "skills" / skill / "SKILL.md").read_text()
    thread_commands = THREAD_ADD_COMMAND.findall(skill_text)

    assert thread_commands
    for thread_command in thread_commands:
        assert main(shlex.split(thread_command)[1:]) == 0, thread_command
        answer = judge("Bash", {"command": thread_command}, rules, helper_folder)
        assert answer is Answer.FREE, (thread_command, answer)
    assert threads(helper_folder / "threads")

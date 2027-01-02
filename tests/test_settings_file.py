import tomllib

import pytest

from jarvia.settings._checks import ConfigError
from jarvia.settings._example import commented_example_config, example_config
from jarvia.settings_file import BY_HAND_ONLY, change_setting, current_settings

FILE_WITH_COMMENTS = """\
# My own introduction.

[watch]
# Which ones to watch.
repositories = ["ada/website"] # the only one
# After the setting.
every_seconds = 60

# Before the character.
[character]
name = "Computer"
# The end.
"""

MODEL_PROBLEM = (
    "brain.model may hold only letters, digits, '.', '-', '_', '[' and ']', "
    "and must not start with '-'"
)
EFFORT_PROBLEM = "brain.effort must be empty or one of low, medium, high, xhigh, max"

EVERY_KEY = [
    f"{section}.{name}"
    for section, table in tomllib.loads(example_config()).items()
    for name in table
]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "config.toml"


def test_a_change_keeps_every_other_line_and_the_comments(path):
    path.write_text(FILE_WITH_COMMENTS)

    change_setting(path, "watch.repositories", '["ada/website", "ada/engine"]')

    assert path.read_text() == FILE_WITH_COMMENTS.replace(
        '["ada/website"]', '["ada/website", "ada/engine"]'
    )


def test_a_commented_out_setting_of_the_template_changes_in_place(path):
    template = "# An introduction.\n\n" + commented_example_config()
    path.write_text(template)

    change_setting(path, "character.address", "boss")

    assert '#address = "sir"\n' in template
    assert path.read_text() == template.replace('#address = "sir"', 'address = "boss"')


@pytest.mark.parametrize(
    "key", [key for key in EVERY_KEY if key.partition(".")[0] not in {"brain", "update"}]
)
def test_every_commented_out_setting_that_is_not_refused_can_be_set(path, key):
    path.write_text(commented_example_config())
    default = tomllib.loads(example_config())
    section, name = key.split(".")
    # Several sections can have a setting of the same name, such as `model`.
    section_lines = example_config().partition(f"[{section}]\n")[2].splitlines()
    line = next(line for line in section_lines if line.startswith(f"{name} = ")).removeprefix(
        f"{name} = "
    )

    change_setting(path, key, line)

    assert len(path.read_text().splitlines()) == len(example_config().splitlines())
    assert tomllib.loads(path.read_text())[section] == {name: default[section][name]}


def test_a_commented_out_setting_of_another_section_stays_as_it_is(path):
    path.write_text('[brain]\n#name = "x"\n\n[character]\n# name = "y" # my note\n')

    change_setting(path, "character.name", "Computer")

    assert path.read_text() == (
        '[brain]\n#name = "x"\n\n[character]\nname = "Computer" # my note\n'
    )


def test_a_setting_that_the_file_does_not_show_goes_into_its_section(path):
    path.write_text(FILE_WITH_COMMENTS)

    change_setting(path, "watch.labels", '["bug"]')

    # Right below the header, where no comment of another setting or section can seem to mean it.
    assert path.read_text() == FILE_WITH_COMMENTS.replace(
        "[watch]\n", '[watch]\nlabels = ["bug"]\n'
    )


@pytest.mark.parametrize(
    ("new_entries", "new_lines"),
    [
        (
            '["ada/website", "ada/engine", "ada/new"]',
            ['"ada/website", # work', '# "ada/old", paused', '"ada/engine",', '"ada/new"'],
        ),
        # The comment beside a removed entry goes with it.
        ('["ada/engine"]', ['# "ada/old", paused', '"ada/engine"']),
        ('["ada/engine", "ada/website"]', []),
    ],
)
def test_a_changed_list_keeps_the_comments_inside(path, new_entries, new_lines):
    path.write_text(
        "[watch]\nrepositories = [\n"
        '  "ada/website", # work\n'
        '  # "ada/old", paused\n'
        '  "ada/engine",\n'
        "] # after\nevery_seconds = 60\n"
    )

    change_setting(path, "watch.repositories", new_entries)

    text = path.read_text()
    assert tomllib.loads(text)["watch"] == {
        "repositories": tomllib.loads(f"x = {new_entries}")["x"],
        "every_seconds": 60,
    }
    for new_line in [*new_lines, "] # after"]:
        assert new_line in text


def test_a_list_can_grow_if_its_last_entry_has_a_comment_and_no_comma(path):
    path.write_text('[watch]\nrepositories = [\n  "ada/website" # work\n]\n')

    change_setting(path, "watch.repositories", '["ada/website", "ada/engine"]')

    text = path.read_text()
    assert tomllib.loads(text)["watch"] == {"repositories": ["ada/website", "ada/engine"]}
    assert "# work" in text


@pytest.mark.parametrize("content", [None, "", "[brain]\n", "[brain]", "[character]"])
def test_a_missing_section_or_file_is_added(path, content):
    if content is not None:
        path.write_text(content)

    change_setting(path, "character.address", "boss")

    assert tomllib.loads(path.read_text())["character"] == {"address": "boss"}


@pytest.mark.parametrize(
    ("key", "value_text", "value"),
    [
        ("watch.every_seconds", "90", 90),
        ("watch.every_seconds", "90.5", 90.5),
        ("watch.labels", '["bug", "to do"]', ["bug", "to do"]),
        ("character.address", '"42"', "42"),
        ("character.address", "my lord", "my lord"),
        ("character.address", '#1 "boss"', '#1 "boss"'),
        ("character.address", 'x"\n[brain]\ncommand = "y', 'x"\n[brain]\ncommand = "y'),
        ("character.address", '"x"\ncommand = "y"', '"x"\ncommand = "y"'),
        ("brain.model", "sonnet", "sonnet"),
        ("brain.model", "claude-made-up-4-5[1m]", "claude-made-up-4-5[1m]"),
        ("brain.effort", "low", "low"),
    ],
)
def test_a_value_is_toml_if_it_parses_and_text_otherwise(path, key, value_text, value):
    change_setting(path, key, value_text)

    section, name = key.split(".")
    assert tomllib.loads(path.read_text()) == {section: {name: value}}


@pytest.mark.parametrize(
    ("key", "value_text", "problem"),
    [
        ("watch.every_seconds", "5", "watch.every_seconds must be a number of 30 or more"),
        ("character.name", "true", "character.name must be a text in quotes"),
        ("character.address", "", "character.address must not be empty"),
        ("character.adress", "boss", "unknown key character.adress"),
        ("made_up.size", "3", "unknown key made_up.size"),
        ("address", "boss", "unknown key address"),
        ("brain.command", "sh", BY_HAND_ONLY),
        ("brain.extra_args", '["--settings", "{}"]', BY_HAND_ONLY),
        ("update.channel", "dev", BY_HAND_ONLY),
        ("brain.model", "--settings", MODEL_PROBLEM),
        ("brain.model", "-x", MODEL_PROBLEM),
        ("brain.model", "made up", MODEL_PROBLEM),
        ("brain.effort", "huge", EFFORT_PROBLEM),
        ("update.made-up", "1", BY_HAND_ONLY),
    ],
)
def test_a_refused_change_leaves_the_folder_as_it_was(path, key, value_text, problem):
    path.write_text(FILE_WITH_COMMENTS)

    with pytest.raises(ConfigError) as refusal:
        change_setting(path, key, value_text)

    assert str(refusal.value) == problem
    assert path.read_text() == FILE_WITH_COMMENTS
    assert list(path.parent.iterdir()) == [path]


def test_the_refusal_says_that_the_setting_is_changed_by_hand():
    assert BY_HAND_ONLY == "This setting is changed by hand only."


@pytest.mark.parametrize("content", [b"[brain\n", b"\xff"])
def test_a_file_that_is_not_toml_is_an_error_and_stays(path, content):
    path.write_bytes(content)

    with pytest.raises(ConfigError, match="not valid TOML"):
        change_setting(path, "character.name", "Computer")
    with pytest.raises(ConfigError, match="not valid TOML"):
        current_settings(path)

    assert path.read_bytes() == content


def test_a_section_that_is_no_section_is_an_error(path):
    path.write_text("character = 5\n")

    with pytest.raises(ConfigError, match="character must be a section"):
        change_setting(path, "character.name", "Computer")
    with pytest.raises(ConfigError, match="character must be a section"):
        current_settings(path)


def test_true_does_not_pass_for_the_number_one(path):
    path.write_text("[conversation]\nacknowledge_after_seconds = 1\n")

    with pytest.raises(ConfigError, match="must be a number"):
        change_setting(path, "conversation.acknowledge_after_seconds", "true")


def test_a_wrong_value_can_be_replaced(path):
    path.write_text("[character]\nname = 5\n")

    change_setting(path, "character.name", "Computer")

    assert path.read_text() == '[character]\nname = "Computer"\n'


def test_a_change_keeps_a_link_the_rights_and_the_line_ends(path, tmp_path):
    real_path = tmp_path / "elsewhere.toml"
    real_path.write_bytes(b'[character]\r\nname = "x" # note\r\n')
    real_path.chmod(0o600)
    path.symlink_to(real_path)

    change_setting(path, "character.name", "Computer")

    assert path.is_symlink()
    assert real_path.read_bytes() == b'[character]\r\nname = "Computer" # note\r\n'
    assert real_path.stat().st_mode & 0o777 == 0o600


def test_the_current_settings_are_those_of_the_file_and_the_defaults(path):
    path.write_text(FILE_WITH_COMMENTS)

    settings = current_settings(path)

    assert settings["character.name"] == "Computer"
    assert settings["character.address"] == "sir"
    assert settings["watch.repositories"] == ["ada/website"]
    assert list(settings) == EVERY_KEY

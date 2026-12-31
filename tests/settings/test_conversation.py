import pytest

from jarvia.config import ConfigError, load_config
from jarvia.settings.conversation import ConversationConfig


@pytest.mark.parametrize("seconds", [0, 0.5, 3])
def test_reads_the_wait_before_an_acknowledgement(config_path, seconds):
    config_path.write_text(
        f'[brain]\nfolder = "/"\n[conversation]\nacknowledge_after_seconds = {seconds}\n'
    )

    conversation = load_config(config_path).section(ConversationConfig)

    assert conversation.acknowledge_after_seconds == seconds


@pytest.mark.parametrize("conversation_section", ["", "[conversation]\n"])
def test_the_wait_before_an_acknowledgement_has_a_default(config_path, conversation_section):
    config_path.write_text(f'[brain]\nfolder = "/"\n{conversation_section}')

    conversation = load_config(config_path).section(ConversationConfig)

    assert conversation.acknowledge_after_seconds == 2.0


@pytest.mark.parametrize(
    ("conversation_line", "problem"),
    [
        ("acknowledge_after = 2", "unknown key conversation.acknowledge_after"),
        ('acknowledge_after_seconds = "2"', "conversation.acknowledge_after_seconds must be a n"),
        ("acknowledge_after_seconds = true", "conversation.acknowledge_after_seconds must be a n"),
        ("acknowledge_after_seconds = -1", "conversation.acknowledge_after_seconds must be a n"),
        ("acknowledge_after_seconds = nan", "conversation.acknowledge_after_seconds must be a n"),
    ],
)
def test_a_wrong_conversation_setting_is_an_error_that_names_the_key(
    config_path, conversation_line, problem
):
    config_path.write_text(f'[brain]\nfolder = "/"\n[conversation]\n{conversation_line}\n')

    with pytest.raises(ConfigError, match=problem):
        load_config(config_path)


def test_a_conversation_that_is_not_a_section_is_an_error_that_names_the_file(config_path):
    config_path.write_text('conversation = "x"\n[brain]\nfolder = "/"\n')

    with pytest.raises(ConfigError) as error_info:
        load_config(config_path)

    assert str(config_path) in str(error_info.value)
    assert "conversation must be a section" in str(error_info.value)

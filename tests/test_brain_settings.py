from jarvia.brain_settings import BrainSettingsFile
from jarvia.claude_brain import BrainChoice


def test_a_missing_file_gives_the_default_choice(tmp_path):
    assert BrainSettingsFile(tmp_path / "config.toml").current_choice() == BrainChoice()


def test_a_choice_is_written_and_read_back(tmp_path):
    settings = BrainSettingsFile(tmp_path / "config.toml")

    assert settings.choose_model("claude-made-up-4-5[1m]") == ""
    assert settings.choose_effort("high") == ""

    assert settings.current_choice() == BrainChoice("claude-made-up-4-5[1m]", "high")


def test_the_default_is_written_as_an_empty_text(tmp_path):
    settings = BrainSettingsFile(tmp_path / "config.toml")
    settings.choose_model("opus")

    assert settings.choose_model("") == ""

    assert settings.current_choice() == BrainChoice()


def test_a_refused_choice_gives_a_note_and_writes_nothing(tmp_path):
    settings = BrainSettingsFile(tmp_path / "config.toml")
    settings.choose_effort("low")

    note = settings.choose_effort("huge")

    assert note.startswith("I could not change the setting: ")
    assert settings.current_choice() == BrainChoice("", "low")


def test_a_model_written_by_hand_that_jarvia_cannot_use_reads_as_the_default(tmp_path):
    config_path = tmp_path / "config.toml"
    config_path.write_text('[brain]\nmodel = "made up"\neffort = "low"\n')

    assert BrainSettingsFile(config_path).current_choice() == BrainChoice("", "low")


def test_a_broken_file_gives_the_default_choice(tmp_path):
    config_path = tmp_path / "config.toml"
    config_path.write_text("[brain\n")

    assert BrainSettingsFile(config_path).current_choice() == BrainChoice()

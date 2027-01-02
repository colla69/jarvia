import os
import time

from jarvia.commands._conversation import _following_brain_settings

WAIT_SECONDS = 6


class FakeModelChoosingBrain:
    def __init__(self):
        self.choices = []
        self.listeners = []

    def ask(self, text):
        yield "fine."

    def use_model(self, model, effort):
        self.choices.append((model, effort))

    def follow_model_name(self, listener):
        self.listeners.append(listener)


def write_settings(config_path, text):
    config_path.write_text(text)
    # A later modification time than the one the watcher saw at its start.
    later = time.time_ns() + 5_000_000_000
    os.utime(config_path, ns=(later, later))


def test_a_change_of_the_settings_file_reaches_the_brain(tmp_path):
    config_path = tmp_path / "config.toml"
    config_path.write_text("")
    brain = FakeModelChoosingBrain()
    named_models = []

    with _following_brain_settings(brain, config_path, named_models.append):
        write_settings(config_path, '[brain]\nmodel = "sonnet"\neffort = "high"\n')
        deadline = time.monotonic() + WAIT_SECONDS
        while not brain.choices:
            assert time.monotonic() < deadline, "the brain did not get the new choice"
            time.sleep(0.05)

    assert brain.choices == [("sonnet", "high")]
    assert brain.listeners == [named_models.append]


def test_a_brain_that_cannot_choose_is_left_alone(tmp_path):
    class PlainBrain:
        def ask(self, text):
            yield "fine."

    with _following_brain_settings(PlainBrain(), tmp_path / "config.toml", print):
        pass

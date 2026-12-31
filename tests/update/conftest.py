import pytest

from jarvia.update.layout import Layout
from update_fakes import add_fake_jarvia


@pytest.fixture
def layout(tmp_path):
    # A space, because a home folder can have one.
    return Layout(tmp_path / "made up helper" / "install")


@pytest.fixture
def wheels_folder(tmp_path):
    """The folder of a speech-to-text package built on the machine. It is empty at first."""
    folder = tmp_path / "made up helper" / "wheels"
    folder.mkdir(parents=True)
    return folder


@pytest.fixture
def add_version(layout):
    """A function that adds a finished version. Its `jarvia` prints the name of the version."""

    def add(name):
        add_fake_jarvia(layout.version_folder(name))
        layout.built_marker(name).touch()
        return layout.version_folder(name)

    return add

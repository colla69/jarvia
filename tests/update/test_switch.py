"""The launcher runs for real here, with `sh`, against made-up versions."""

import os
import subprocess

import pytest

from jarvia.update import UpdateError
from jarvia.update.layout import linked_version, running_version
from jarvia.update.switch import mark_healthy, report_rollback, switch_to, write_launcher


@pytest.fixture
def launch(layout):
    """A function that starts the launcher and returns what the started Jarvia printed."""

    def start():
        completed = subprocess.run(
            ["/bin/sh", str(layout.launcher)], cwd="/", capture_output=True, text=True
        )
        return completed.stdout.strip()

    return start


@pytest.fixture
def two_versions(layout, add_version):
    """The version "old" works, and the update to "new" has just happened."""
    for name in ["old", "new"]:
        add_version(name)
        switch_to(layout, name)
    write_launcher(layout)


def test_the_first_switch_has_no_previous_version(layout, add_version):
    add_version("first")

    switch_to(layout, "first")

    assert linked_version(layout.current) == "first"
    assert linked_version(layout.previous) is None


def test_a_switch_remembers_the_version_before(layout, two_versions):
    assert layout.current.resolve() == layout.version_folder("new").resolve()
    assert layout.previous.resolve() == layout.version_folder("old").resolve()


def test_a_switch_to_the_same_version_keeps_the_way_back(layout, two_versions):
    switch_to(layout, "new")

    assert linked_version(layout.previous) == "old"


def test_the_three_newest_versions_and_the_linked_ones_stay(layout, add_version):
    # Both linked versions are older than the three newest.
    add_version("running")
    switch_to(layout, "running")
    for age, name in enumerate(["newest", "second", "third", "fourth", "linked", "running"]):
        add_version(name)
        os.utime(layout.built_marker(name), (1_000 - age, 1_000 - age))
    (layout.versions / "half-made").mkdir()
    (layout.versions / "failed.txt").write_text("broken\n")

    switch_to(layout, "linked")

    names = {path.name for path in layout.versions.iterdir()}
    assert names == {"newest", "second", "third", "linked", "running", "failed.txt"}


def test_the_launcher_starts_the_current_version_and_counts(layout, two_versions, launch):
    assert launch() == "new run"

    assert len((layout.version_folder("new") / "starts").read_text().splitlines()) == 1
    assert linked_version(layout.current) == "new"


def test_the_launcher_goes_back_after_two_starts_that_did_not_work(layout, two_versions, launch):
    assert [launch(), launch(), launch(), launch()] == ["new run", "new run", "old run", "old run"]

    assert linked_version(layout.current) == "old"
    assert layout.current.resolve() == layout.version_folder("old").resolve()
    assert layout.rolled_back.read_text() == "new\n"


def test_the_launcher_stays_with_a_healthy_version(layout, two_versions, launch):
    launch()
    mark_healthy(layout, "new")

    assert {launch() for _ in range(4)} == {"new run"}
    assert not layout.rolled_back.exists()


def test_the_launcher_goes_on_with_the_only_version(layout, add_version, launch):
    add_version("only")
    switch_to(layout, "only")
    write_launcher(layout)

    assert {launch() for _ in range(4)} == {"only run"}
    assert not layout.rolled_back.exists()


def test_the_launcher_does_not_go_back_and_forth(layout, two_versions, launch):
    """After the way back, `previous` is the version that runs, whatever happens to it."""
    assert [launch() for _ in range(8)][2:] == ["old run"] * 6
    assert layout.rolled_back.read_text() == "new\n"


def test_the_way_back_skips_a_version_that_never_started(layout, two_versions, add_version, launch):
    mark_healthy(layout, "old")
    add_version("newer")

    switch_to(layout, "newer")

    assert [launch() for _ in range(3)] == ["newer run", "newer run", "old run"]


def test_the_way_back_follows_the_versions_that_started(layout, two_versions, add_version):
    mark_healthy(layout, "old")
    mark_healthy(layout, "new")
    add_version("newer")

    switch_to(layout, "newer")

    assert linked_version(layout.previous) == "new"


def test_a_rollback_is_said_once_and_remembered(layout, two_versions, launch):
    for _ in range(3):
        launch()
    helper_folder = layout.data_folder.parent

    report_rollback(layout, helper_folder)
    report_rollback(layout, helper_folder)

    [notice] = (helper_folder / "notices").glob("*.txt")
    assert notice.read_text() == (
        "The update to new did not start, so I went back to the version before."
    )
    assert not layout.rolled_back.exists()
    assert layout.failed_names() == {"new"}


def test_a_process_knows_whether_it_is_an_installed_version(layout, two_versions, monkeypatch):
    assert running_version(layout) is None

    monkeypatch.setattr("sys.prefix", str(layout.current / "venv"))

    assert running_version(layout) == "new"


def test_a_second_update_at_the_same_time_is_refused(layout):
    with layout.locked(), pytest.raises(UpdateError, match="Another update is running"):  # noqa: SIM117
        with layout.locked():
            pass

    with layout.locked():
        pass

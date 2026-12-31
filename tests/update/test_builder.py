"""No test here uses the network. The repository is a folder, and pip is a fake."""

import subprocess
import sys

import pytest

from jarvia.update import BuildFailed, UpdateError
from jarvia.update.builder import Builder, run_command
from update_fakes import FakeTools, Remote


@pytest.fixture
def remote(tmp_path):
    return Remote(tmp_path / "remote")


@pytest.fixture
def tools():
    return FakeTools()


@pytest.fixture
def builder(layout, remote, wheels_folder, tools):
    return Builder(layout, str(remote.folder), "dev", wheels_folder, tools.run)


def test_a_new_commit_gets_its_own_folder_and_is_checked(builder, layout, remote, tools):
    name = remote.commit("feat: speak")

    assert builder.build_newest() == name

    folder = layout.versions / name
    assert (folder / "jarvia.txt").read_text() == "feat: speak"
    assert layout.is_built(name)
    assert tools.steps()[-3:] == ["venv", "pip", "selfcheck"]
    venv_command, pip_command, check_command = tools.commands[-3:]
    assert venv_command == [sys.executable, "-P", "-m", "venv", str(folder / "venv")]
    assert pip_command[0] == str(folder / "venv" / "bin" / "python")
    # Not editable: a later change in the folder must not change the installed Jarvia.
    assert "install" in pip_command and not {"-e", "--editable"} & set(pip_command)
    assert check_command == [str(folder / "venv" / "bin" / "jarvia"), "selfcheck"]
    newest = layout.newest_version()
    assert newest is not None and newest.name == name


def test_a_build_never_touches_the_current_version(builder, layout, remote):
    remote.commit("feat: speak")

    builder.build_newest()

    assert not layout.current.is_symlink()


def test_nothing_is_built_when_there_is_nothing_new(builder, remote, tools):
    name = remote.commit("feat: speak")
    builder.build_newest()
    tools.commands.clear()

    assert builder.build_newest() == name

    assert set(tools.steps()) == {"git"}


def test_a_failing_self_check_removes_the_version_and_is_remembered(builder, layout, remote, tools):
    name = remote.commit("feat: break")
    tools.fail("selfcheck", "ImportError: no module named made_up")

    with pytest.raises(BuildFailed) as error_info:
        builder.build_newest()

    assert error_info.value.name == name
    assert str(error_info.value) == (
        f"The new version {name} did not pass its self-check: ImportError: no module named made_up"
    )
    assert not layout.version_folder(name).exists()
    assert (layout.versions / "failed.txt").read_text() == f"{name}\n"


def test_a_failed_commit_is_not_built_again_but_the_next_one_is(builder, layout, remote, tools):
    failed_name = remote.commit("feat: break")
    layout.versions.mkdir(parents=True)
    layout.add_failed(failed_name)

    with pytest.raises(UpdateError, match=f"{failed_name} failed before"):
        builder.build_newest()
    assert set(tools.steps()) == {"git"}

    fixed_name = remote.commit("fix: repair")
    assert builder.build_newest() == fixed_name


def test_a_version_that_the_launcher_left_a_moment_ago_counts_as_failed(builder, layout, remote):
    name = remote.commit("feat: break")
    layout.data_folder.mkdir(parents=True)
    layout.rolled_back.write_text(f"{name}\n")

    with pytest.raises(UpdateError, match="failed before"):
        builder.build_newest()


@pytest.mark.parametrize("step", ["venv", "pip"])
def test_a_build_that_fails_on_the_way_is_a_failed_build_and_is_tried_again(
    builder, layout, remote, tools, step
):
    """The owner must hear of it, but pip may only have lost the network for a moment."""
    name = remote.commit("feat: speak")
    tools.fail(step, "ERROR: made-up network problem")

    with pytest.raises(BuildFailed, match="failed: ERROR: made-up network problem") as error_info:
        builder.build_newest()
    assert error_info.value.name == name
    assert not layout.version_folder(name).exists()
    assert layout.failed_names() == set()

    tools.failing.clear()
    assert builder.build_newest() == name


def test_a_half_made_version_is_built_anew(builder, layout, remote):
    name = remote.commit("feat: speak")
    leftover = layout.version_folder(name) / "leftover"
    leftover.mkdir(parents=True)

    builder.build_newest()

    assert not leftover.exists()
    assert layout.is_built(name)


def test_a_missing_repository_or_branch_is_an_error(
    layout, remote, wheels_folder, tools, tmp_path
):
    remote.commit("feat: speak")

    for repository, branch in [(tmp_path / "missing", "dev"), (remote.folder, "missing")]:
        with pytest.raises(UpdateError, match="^git fetch failed: ") as error_info:
            Builder(layout, str(repository), branch, wheels_folder, tools.run).build_newest()
        assert not isinstance(error_info.value, BuildFailed)


def test_a_branch_without_common_history_replaces_the_old_one(
    builder, layout, wheels_folder, tmp_path, tools
):
    other_remote = Remote(tmp_path / "other")
    name = other_remote.commit("feat: start again")
    Remote(tmp_path / "first").commit("feat: speak")
    Builder(layout, str(tmp_path / "first"), "dev", wheels_folder, tools.run).build_newest()

    other_builder = Builder(layout, str(other_remote.folder), "dev", wheels_folder, tools.run)
    assert other_builder.build_newest() == name


def test_the_news_are_the_subject_lines_of_all_new_commits(builder, remote):
    old_name = remote.commit("feat: speak")
    for subject in ["feat: one", "feat: two", "fix: three", "docs: four"]:
        remote.commit(subject)
    new_name = builder.build_newest()

    news = builder.new_subject_lines(old_name, new_name)
    assert news == ["docs: four", "fix: three", "feat: two", "feat: one"]
    assert builder.new_subject_lines("0123456789", new_name) == []


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (FileNotFoundError(2, "No such file"), "git cannot be started: No such file"),
        (subprocess.TimeoutExpired("git", 1), "git took too long"),
    ],
)
def test_a_program_that_cannot_run_is_one_line(layout, wheels_folder, error, message):
    def run(command):
        raise error

    with pytest.raises(UpdateError, match=message):
        Builder(layout, "/made-up", "dev", wheels_folder, run).build_newest()


def test_the_commands_ask_for_no_login_and_get_no_settings_of_the_owner(monkeypatch):
    monkeypatch.setenv("GIT_DIR", "/made-up")
    monkeypatch.setenv("PYTHONPATH", "/made-up")
    script = (
        "import os; print([os.environ.get(name) for name in "
        "['GIT_TERMINAL_PROMPT', 'GIT_ASKPASS', 'GIT_CONFIG_GLOBAL', 'GIT_DIR', 'PYTHONPATH']])"
    )

    completed = run_command([sys.executable, "-c", script])

    assert completed.stdout == "['0', '', '/dev/null', None, None]\n"


def test_a_built_engine_goes_into_the_new_version_after_the_normal_install(
    builder, layout, remote, wheels_folder, tools
):
    wheel = wheels_folder / "pywhispercpp-1.3.0-cp312-cp312-linux_x86_64.whl"
    wheel.write_bytes(b"made up")
    name = remote.commit("feat: speak")

    builder.build_newest()

    assert tools.steps()[-4:] == ["venv", "pip", "engine", "selfcheck"]
    python = str(layout.versions / name / "venv" / "bin" / "python")
    assert tools.commands[-2] == [
        python,
        "-P",
        "-m",
        "pip",
        "install",
        "--force-reinstall",
        "--no-deps",
        "--no-index",
        str(wheel),
    ]


def test_without_a_built_engine_the_ready_made_one_stays(builder, remote, tools):
    remote.commit("feat: speak")

    builder.build_newest()

    assert "engine" not in tools.steps()


def test_a_failing_engine_install_fails_the_update(builder, layout, remote, wheels_folder, tools):
    (wheels_folder / "pywhispercpp-1.3.0-cp312-cp312-linux_x86_64.whl").write_bytes(b"made up")
    name = remote.commit("feat: speak")
    tools.fail("engine", "ERROR: not a valid wheel")

    with pytest.raises(BuildFailed) as error_info:
        builder.build_newest()

    assert str(error_info.value) == (
        "Installing the built speech-to-text engine failed: pip failed: ERROR: not a valid wheel"
    )
    assert not layout.version_folder(name).exists()
    # Like a failed pip install: the next update tries this version again.
    assert name not in layout.failed_names()

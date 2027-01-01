"""No test here uses the network, the real helper folder or the real service manager."""

import re

import pytest

from fakes import FakeBrain
from jarvia.cli import main
from jarvia.update.layout import installed_layout, linked_version
from jarvia.update.watcher import NewVersion, write_news
from update_fakes import FakeAutostart, FakeTools, Remote

NOT_INSTALLED_LINE = (
    "This Jarvia runs from a working folder. "
    "Set up the self-updating copy with: jarvia update install\n"
)


@pytest.fixture
def autostart(monkeypatch):
    fake = FakeAutostart()
    monkeypatch.setattr("jarvia.commands.update.system_autostart", lambda: fake)
    return fake


@pytest.fixture
def tools(monkeypatch):
    fake = FakeTools()
    monkeypatch.setattr("jarvia.commands.update.run_command", fake.run)
    return fake


@pytest.fixture
def remote(tmp_path, config_path, autostart, tools):
    remote = Remote(tmp_path / "remote")
    config_path.write_text(f"[update]\nrepository = '{remote.folder}'\n")
    return remote


@pytest.fixture
def layout(config_path):
    return installed_layout()


def test_install_builds_and_switches_and_leaves_the_service_alone(
    remote, autostart, layout, capsys
):
    name = remote.commit("feat: speak")

    assert main(["update", "install"]) == 0

    assert linked_version(layout.current) == name
    assert layout.launcher.read_text().startswith("#!/bin/sh\n")
    assert autostart.actions == []
    assert capsys.readouterr() == (
        f"Installed Jarvia {name} in {layout.data_folder}.\n"
        "To start it at each login, run: jarvia service install\n",
        "",
    )


def test_install_rewrites_an_installed_service(remote, autostart, capsys):
    remote.commit("feat: speak")
    autostart.is_installed = True

    assert main(["update", "install"]) == 0

    assert autostart.actions == ["install"]
    assert "The service at login now starts this copy" in capsys.readouterr().out


def test_install_creates_a_missing_helper_folder_with_its_files(
    tmp_path, monkeypatch, remote, config_path
):
    remote.commit("feat: speak")
    helper_folder = tmp_path / "new-helper"
    monkeypatch.setenv("JARVIA_HOME", str(helper_folder))
    monkeypatch.setattr("jarvia.settings.update.DEFAULT_REPOSITORY", str(remote.folder))

    assert main(["update", "install"]) == 0

    assert (helper_folder / "CLAUDE.md").is_file()
    assert (helper_folder / "install" / "launcher.sh").is_file()


@pytest.mark.parametrize("is_running", [True, False])
def test_now_updates_and_restarts_only_a_running_service(
    remote, autostart, layout, capsys, is_running
):
    old_name = remote.commit("feat: speak")
    main(["update", "install"])
    capsys.readouterr()
    remote.commit("feat: hear")
    new_name = remote.commit("fix: hear better")
    autostart.is_running = is_running

    assert main(["update", "now"]) == 0

    assert capsys.readouterr() == (
        f"Updated to {new_name}: fix: hear better; feat: hear.\n",
        "",
    )
    assert linked_version(layout.current) == new_name
    assert linked_version(layout.previous) == old_name
    assert autostart.actions == (["restart"] if is_running else [])


def test_now_without_news_changes_nothing(remote, autostart, capsys):
    remote.commit("feat: speak")
    main(["update", "install"])
    capsys.readouterr()
    autostart.is_running = True

    assert main(["update", "now"]) == 0

    assert capsys.readouterr() == ("Already up to date.\n", "")
    assert autostart.actions == []


def test_a_broken_version_does_not_replace_the_current_one(
    remote, autostart, tools, layout, capsys
):
    old_name = remote.commit("feat: speak")
    main(["update", "install"])
    capsys.readouterr()
    remote.commit("feat: break")
    tools.fail("selfcheck", "made-up problem")
    autostart.is_running = True

    assert main(["update", "now"]) == 1

    printed = capsys.readouterr()
    assert printed.out == ""
    assert "did not pass its self-check: made-up problem\n" in printed.err
    assert linked_version(layout.current) == old_name
    assert autostart.actions == []


def test_status_names_the_running_and_the_newest_version(remote, tools, layout, capsys):
    old_name = remote.commit("feat: speak")
    main(["update", "install"])
    new_name = remote.commit("feat: break")
    tools.fail("selfcheck", "made-up problem")
    main(["update", "now"])
    capsys.readouterr()

    assert main(["update", "status"]) == 0

    assert re.fullmatch(
        rf"Jarvia runs version {old_name}\. The newest one I know is {new_name}, "
        r"checked on \d{4}-\d\d-\d\d \d\d:\d\d\.\n",
        capsys.readouterr().out,
    )


@pytest.mark.parametrize("action", ["now", "status"])
def test_a_working_folder_does_not_update_itself(remote, tools, layout, capsys, action):
    assert main(["update", action]) == 1

    assert capsys.readouterr() == ("", NOT_INSTALLED_LINE)
    assert tools.commands == []
    assert not layout.data_folder.exists()


def test_a_wrong_helper_folder_is_one_line(monkeypatch, capsys):
    monkeypatch.setenv("JARVIA_HOME", "made-up")

    assert main(["update", "install"]) == 1

    assert capsys.readouterr().err.startswith("JARVIA_HOME must start with")


def test_update_without_an_action_prints_the_help_of_jarvia(capsys):
    assert main(["update"]) == 0

    assert "usage: jarvia [-h]" in capsys.readouterr().out


def test_run_marks_an_installed_version_as_healthy_and_reports_the_way_back(
    remote, layout, desk, tmp_path, monkeypatch
):
    name = remote.commit("feat: speak")
    main(["update", "install"])
    layout.rolled_back.write_text("0123456789\n")
    monkeypatch.setattr("sys.prefix", str(layout.current / "venv"))

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert (layout.version_folder(name) / "healthy").exists()
    assert layout.failed_names() == {"0123456789"}
    assert not layout.rolled_back.exists()


def test_run_says_the_news_of_an_installed_version_at_its_start(
    remote, layout, desk, tmp_path, monkeypatch
):
    name = remote.commit("feat: speak")
    main(["update", "install"])
    write_news(layout.news, NewVersion(name, ("feat: speak",)))
    monkeypatch.setattr("sys.prefix", str(layout.current / "venv"))
    notices = []
    monkeypatch.setattr(
        "jarvia.update.watcher.write_notice", lambda folder, text: notices.append((folder, text))
    )

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert notices == [(tmp_path / "notices", "Updated: feat: speak.")]
    assert not layout.news.exists()


def test_run_from_a_working_folder_leaves_the_installed_copy_alone(remote, layout, desk):
    name = remote.commit("feat: speak")
    main(["update", "install"])
    layout.rolled_back.write_text("0123456789\n")

    assert main(["run"], lambda config, _: FakeBrain([])) == 0

    assert not (layout.version_folder(name) / "healthy").exists()
    assert layout.rolled_back.exists()

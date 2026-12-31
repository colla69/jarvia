import pytest

from jarvia.autostart import AutostartError, AutostartStatus
from jarvia.cli import main


class FakeAutostart:
    def __init__(self, status=None, error=None):
        self.actions = []
        self._status = status
        self._error = error

    def _record(self, action):
        self.actions.append(action)
        if self._error is not None:
            raise self._error

    def install(self):
        self._record("install")

    def uninstall(self):
        self._record("uninstall")

    def status(self):
        self._record("status")
        return self._status


@pytest.mark.parametrize(
    ("action", "line"),
    [
        ("install", "Jarvia now starts when you log in."),
        ("uninstall", "Jarvia no longer starts by itself."),
    ],
)
def test_service_switches_the_start_at_login(monkeypatch, capsys, action, line):
    autostart = FakeAutostart()
    monkeypatch.setattr("jarvia.commands.service.system_autostart", lambda: autostart)

    assert main(["service", action]) == 0

    assert autostart.actions == [action]
    assert capsys.readouterr() == (f"{line}\n", "")


@pytest.mark.parametrize(
    ("is_installed", "is_running", "line"),
    [
        (True, True, "Jarvia starts when you log in, and the service is running."),
        (True, False, "Jarvia starts when you log in, but the service is not running."),
        (False, True, "Jarvia does not start when you log in, but the service is running."),
        (False, False, "Jarvia does not start when you log in, and the service is not running."),
    ],
)
def test_service_status_is_one_sentence(monkeypatch, capsys, is_installed, is_running, line):
    autostart = FakeAutostart(AutostartStatus(is_installed, is_running))
    monkeypatch.setattr("jarvia.commands.service.system_autostart", lambda: autostart)

    assert main(["service", "status"]) == 0

    assert capsys.readouterr() == (f"{line}\n", "")


@pytest.mark.parametrize("action", ["install", "uninstall", "status"])
@pytest.mark.parametrize("error", [AutostartError("Made-up problem"), OSError("Made-up problem")])
def test_a_service_error_prints_one_line_to_stderr_and_fails(monkeypatch, capsys, action, error):
    monkeypatch.setattr(
        "jarvia.commands.service.system_autostart", lambda: FakeAutostart(error=error)
    )

    assert main(["service", action]) == 1

    assert capsys.readouterr() == ("", "Made-up problem\n")


def test_a_wrong_helper_folder_stops_only_the_install(monkeypatch, capsys):
    autostart = FakeAutostart()
    monkeypatch.setattr("jarvia.commands.service.system_autostart", lambda: autostart)
    monkeypatch.setenv("JARVIA_HOME", "made-up/helper")

    assert main(["service", "install"]) == 1
    assert capsys.readouterr() == (
        "",
        'JARVIA_HOME must start with "/" or "~/": "made-up/helper"\n',
    )
    assert main(["service", "uninstall"]) == 0

    assert autostart.actions == ["uninstall"]


def test_service_on_another_system_says_so_and_fails(monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")

    assert main(["service", "install"]) == 1

    assert capsys.readouterr() == (
        "",
        "Starting at login is not supported on this system yet.\n",
    )


def test_service_without_an_action_prints_the_help_of_jarvia_and_succeeds(capsys):
    assert main(["service"]) == 0

    assert "usage: jarvia [-h]" in capsys.readouterr().out

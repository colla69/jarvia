"""No test here runs `systemctl` or `launchctl`, or writes outside `tmp_path`."""

import configparser
import plistlib
import subprocess
import sys

import pytest

from jarvia.autostart import (
    AutostartError,
    AutostartStatus,
    LaunchAgentAutostart,
    SystemdAutostart,
    UnsupportedSystem,
    run_system_command,
    system_autostart,
)

START_COMMAND = ["/made-up/venv/bin/python", "-m", "jarvia", "run"]
MOVED_COMMAND = ["/moved/python", "-m", "jarvia", "run"]
SEARCH_PATH = "/made-up/bin:/usr/bin"
ENVIRONMENT = {"PATH": SEARCH_PATH}

RELOAD = ["systemctl", "--user", "daemon-reload"]
ENABLE_NOW = ["systemctl", "--user", "enable", "--now", "jarvia.service"]
ENABLE = ["systemctl", "--user", "enable", "jarvia.service"]
RESTART = ["systemctl", "--user", "restart", "jarvia.service"]
DISABLE_NOW = ["systemctl", "--user", "disable", "--now", "jarvia.service"]
IS_ENABLED = ["systemctl", "--user", "is-enabled", "jarvia.service"]
IS_ACTIVE = ["systemctl", "--user", "is-active", "jarvia.service"]

PRINT = ["launchctl", "print", "gui/501/io.github.jarvia"]
BOOTOUT = ["launchctl", "bootout", "gui/501/io.github.jarvia"]


class FakeSystem:
    """Records each command. `answers` holds the results by the verb of the command."""

    def __init__(self):
        self.commands = []
        self.answers = {}

    def answer(self, verb, returncode=0, stdout="", stderr=""):
        self.answers[verb] = (returncode, stdout, stderr)

    def run(self, command):
        self.commands.append(command)
        verb = next(word for word in command[1:] if not word.startswith("-"))
        return subprocess.CompletedProcess(command, *self.answers.get(verb, (0, "", "")))


class FakeLaunchd(FakeSystem):
    """Knows whether the agent is loaded. After a bootout it stays for `lingering_prints`."""

    def __init__(self):
        super().__init__()
        self.is_loaded = False
        self.lingering_prints = 0

    def run(self, command):
        if command[1] == "print":
            self.answer("print", 0 if self.is_loaded else 113, "\tstate = running\n")
            if self.is_loaded and BOOTOUT in self.commands:
                self.is_loaded = self.lingering_prints > 0
                self.lingering_prints -= 1
        completed = super().run(command)
        if command[1] == "bootout" and completed.returncode == 0:
            self.is_loaded = self.lingering_prints > 0
        if command[1] == "bootstrap" and completed.returncode == 0:
            self.is_loaded = True
        return completed


@pytest.fixture
def systemd():
    return FakeSystem()


@pytest.fixture
def unit_path(tmp_path):
    return tmp_path / "systemd" / "user" / "jarvia.service"


@pytest.fixture
def linux(systemd, unit_path):
    return SystemdAutostart(unit_path, START_COMMAND, ENVIRONMENT, systemd.run)


@pytest.fixture
def launchd():
    return FakeLaunchd()


@pytest.fixture
def plist_path(tmp_path):
    return tmp_path / "LaunchAgents" / "io.github.jarvia.plist"


@pytest.fixture
def bootstrap(plist_path):
    return ["launchctl", "bootstrap", "gui/501", str(plist_path)]


@pytest.fixture
def macos(launchd, plist_path):
    return LaunchAgentAutostart(
        plist_path, START_COMMAND, ENVIRONMENT, 501, launchd.run, sleep=lambda seconds: None
    )


def read_unit(path):
    unit = configparser.ConfigParser(interpolation=None)
    unit.optionxform = str
    unit.read_string(path.read_text())
    return {section: dict(unit[section]) for section in unit.sections()}


def test_the_unit_starts_jarvia_with_the_desktop_and_again_after_a_failure(linux, unit_path):
    linux.install()

    assert read_unit(unit_path) == {
        "Unit": {
            "Description": "Jarvia",
            "PartOf": "graphical-session.target",
            "After": "graphical-session.target",
        },
        "Service": {
            "ExecStart": '"/made-up/venv/bin/python" "-m" "jarvia" "run"',
            "Environment": f'"PATH={SEARCH_PATH}"',
            "Restart": "on-failure",
            "RestartSec": "5",
            "RestartPreventExitStatus": "2",
            "KillMode": "process",
        },
        "Install": {"WantedBy": "graphical-session.target"},
    }


def test_the_unit_escapes_what_systemd_would_replace(systemd, unit_path):
    environment = {"PATH": "/50%/bin", "JARVIA_HOME": '/a b/"helper"'}
    command = ['/a b/100%/"q"\\/python', "-m", "jarvia", "run"]
    SystemdAutostart(unit_path, command, environment, systemd.run).install()

    service = read_unit(unit_path)["Service"]
    assert service["ExecStart"] == '"/a b/100%%/\\"q\\"\\\\/python" "-m" "jarvia" "run"'
    assert service["Environment"] == '"PATH=/50%%/bin" "JARVIA_HOME=/a b/\\"helper\\""'


def test_linux_install_reloads_and_then_enables(linux, systemd):
    linux.install()

    assert systemd.commands == [RELOAD, ENABLE_NOW]


def test_a_second_linux_install_rewrites_the_unit_and_restarts(linux, systemd, unit_path):
    linux.install()
    systemd.commands.clear()
    moved = SystemdAutostart(unit_path, MOVED_COMMAND, ENVIRONMENT, systemd.run)

    moved.install()

    assert read_unit(unit_path)["Service"]["ExecStart"] == '"/moved/python" "-m" "jarvia" "run"'
    assert systemd.commands == [RELOAD, ENABLE, RESTART]


def test_each_linux_install_reloads_the_new_unit(systemd, unit_path):
    reloaded_commands = []

    def run(command):
        if command == RELOAD:
            reloaded_commands.append(read_unit(unit_path)["Service"]["ExecStart"])
        return systemd.run(command)

    for command in [START_COMMAND, MOVED_COMMAND]:
        SystemdAutostart(unit_path, command, ENVIRONMENT, run).install()

    assert reloaded_commands == [
        '"/made-up/venv/bin/python" "-m" "jarvia" "run"',
        '"/moved/python" "-m" "jarvia" "run"',
    ]


def test_linux_uninstall_disables_removes_the_unit_and_reloads(linux, systemd, unit_path):
    linux.install()
    systemd.commands.clear()
    unit_existed_at = []

    def run(command):
        unit_existed_at.append(unit_path.exists())
        return systemd.run(command)

    SystemdAutostart(unit_path, START_COMMAND, ENVIRONMENT, run).uninstall()

    assert systemd.commands == [DISABLE_NOW, RELOAD]
    assert unit_existed_at == [True, False]


def test_linux_uninstall_without_a_unit_runs_nothing(linux, systemd):
    linux.uninstall()

    assert systemd.commands == []


@pytest.mark.parametrize(
    ("enabled", "active", "expected"),
    [
        ((0, "enabled\n"), (0, "active\n"), AutostartStatus(is_installed=True, is_running=True)),
        ((0, "enabled\n"), (3, "failed\n"), AutostartStatus(is_installed=True, is_running=False)),
        (
            (1, "disabled\n"),
            (0, "active\n"),
            AutostartStatus(is_installed=False, is_running=True),
        ),
        (
            (4, "not-found\n"),
            (4, "inactive\n"),
            AutostartStatus(is_installed=False, is_running=False),
        ),
    ],
)
def test_linux_status(linux, systemd, enabled, active, expected):
    systemd.answer("is-enabled", *enabled)
    systemd.answer("is-active", *active)

    assert linux.status() == expected
    assert systemd.commands == [IS_ENABLED, IS_ACTIVE]


def test_linux_status_fails_when_systemd_cannot_be_asked(linux, systemd):
    systemd.answer("is-enabled", 1, "", "Failed to connect to bus\n")
    systemd.answer("is-active", 1, "", "Failed to connect to bus\n")

    with pytest.raises(AutostartError, match="^Failed to connect to bus$"):
        linux.status()


def test_a_failing_system_command_raises_its_error_in_one_line(linux, systemd):
    systemd.answer("enable", 1, "", "Job failed.\nSee the made-up log.\n")

    with pytest.raises(AutostartError, match=r"^Job failed\. See the made-up log\.$"):
        linux.install()


def test_a_command_that_fails_silently_is_named(linux, systemd):
    systemd.answer("daemon-reload", 7)

    with pytest.raises(AutostartError, match="^systemctl --user daemon-reload failed with code 7"):
        linux.install()


def test_the_unit_stays_when_it_cannot_be_disabled(linux, systemd, unit_path):
    linux.install()
    systemd.answer("disable", 1, "", "Made-up problem\n")

    with pytest.raises(AutostartError):
        linux.uninstall()

    assert unit_path.exists()


def test_the_plist_starts_jarvia_at_login_and_again_after_a_crash(macos, plist_path):
    macos.install()

    assert plistlib.loads(plist_path.read_bytes()) == {
        "Label": "io.github.jarvia",
        "ProgramArguments": START_COMMAND,
        "EnvironmentVariables": {"PATH": SEARCH_PATH},
        "RunAtLoad": True,
        "KeepAlive": {"Crashed": True},
    }


def test_macos_install_loads_the_agent(macos, launchd, bootstrap):
    macos.install()

    assert launchd.commands == [PRINT, bootstrap]


def test_a_second_macos_install_waits_for_the_old_agent_to_end(
    macos, launchd, plist_path, bootstrap
):
    macos.install()
    launchd.commands.clear()
    launchd.lingering_prints = 1
    moved = LaunchAgentAutostart(
        plist_path, MOVED_COMMAND, ENVIRONMENT, 501, launchd.run, sleep=lambda seconds: None
    )

    moved.install()

    assert plistlib.loads(plist_path.read_bytes())["ProgramArguments"][0] == "/moved/python"
    assert launchd.commands[:2] == [PRINT, BOOTOUT]
    assert launchd.commands[-2:] == [PRINT, bootstrap]
    assert launchd.is_loaded


def test_each_macos_install_loads_the_new_file(launchd, plist_path):
    loaded_programs = []

    def run(command):
        if command[1] == "bootstrap":
            agent = plistlib.loads(plist_path.read_bytes())
            loaded_programs.append(agent["ProgramArguments"][0])
        return launchd.run(command)

    for command in [START_COMMAND, MOVED_COMMAND]:
        LaunchAgentAutostart(plist_path, command, ENVIRONMENT, 501, run).install()

    assert loaded_programs == ["/made-up/venv/bin/python", "/moved/python"]


def test_a_bootout_that_reports_an_error_but_ends_the_agent_is_enough(macos, launchd, plist_path):
    macos.install()
    launchd.lingering_prints = 1
    launchd.answer("bootout", 36, "", "Made-up: still in progress\n")

    macos.uninstall()

    assert not launchd.is_loaded
    assert not plist_path.exists()


def test_macos_install_gives_up_when_the_old_agent_does_not_end(macos, launchd, bootstrap):
    macos.install()
    launchd.commands.clear()
    launchd.lingering_prints = 1_000_000

    with pytest.raises(AutostartError, match="did not stop"):
        macos.install()

    assert bootstrap not in launchd.commands


def test_macos_uninstall_unloads_the_agent_and_removes_the_file(macos, launchd, plist_path):
    macos.install()
    launchd.commands.clear()

    macos.uninstall()

    assert launchd.commands[:2] == [PRINT, BOOTOUT]
    assert not plist_path.exists()


def test_macos_uninstall_removes_the_file_of_an_agent_that_is_not_loaded(
    macos, launchd, plist_path
):
    macos.install()
    launchd.is_loaded = False
    launchd.commands.clear()

    macos.uninstall()

    assert launchd.commands == [PRINT]
    assert not plist_path.exists()


def test_a_failing_launchctl_raises_its_error_and_keeps_the_file(macos, launchd, plist_path):
    macos.install()
    launchd.lingering_prints = 1_000_000
    launchd.answer("bootout", 5, "", "Boot-out failed: 5: Made-up problem\n")

    with pytest.raises(AutostartError, match="^Boot-out failed: 5: Made-up problem$"):
        macos.uninstall()

    assert plist_path.exists()


@pytest.mark.parametrize("is_installed", [True, False])
@pytest.mark.parametrize(
    ("print_answer", "is_running"),
    [
        ((0, "gui/501/io.github.jarvia = {\n\tstate = running\n}\n"), True),
        ((0, "gui/501/io.github.jarvia = {\n\tstate = not running\n}\n"), False),
        ((113, "", "Could not find service\n"), False),
    ],
)
def test_macos_status(plist_path, is_installed, print_answer, is_running):
    system = FakeSystem()
    system.answer("print", *print_answer)
    if is_installed:
        plist_path.parent.mkdir()
        plist_path.touch()

    status = LaunchAgentAutostart(plist_path, START_COMMAND, ENVIRONMENT, 501, system.run).status()

    assert status == AutostartStatus(is_installed=is_installed, is_running=is_running)
    assert system.commands == [PRINT]


def test_linux_gets_a_unit_in_the_config_folder_of_the_user(tmp_path, monkeypatch, systemd):
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "settings"))
    monkeypatch.setenv("PATH", SEARCH_PATH)

    system_autostart(systemd.run).install()

    service = read_unit(tmp_path / "settings" / "systemd" / "user" / "jarvia.service")["Service"]
    assert service["ExecStart"] == f'"{sys.executable}" "-m" "jarvia" "run"'
    assert service["Environment"] == f'"PATH={SEARCH_PATH}"'


def test_macos_gets_a_launch_agent_in_the_library_of_the_user(tmp_path, monkeypatch, launchd):
    monkeypatch.setattr("sys.platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path))

    system_autostart(launchd.run).install()

    agent_path = tmp_path / "Library" / "LaunchAgents" / "io.github.jarvia.plist"
    assert plistlib.loads(agent_path.read_bytes())["ProgramArguments"][0] == sys.executable


@pytest.mark.parametrize(
    ("value", "variables"),
    [
        ("~/other-helper", {"PATH": SEARCH_PATH, "JARVIA_HOME": "~/other-helper"}),
        ("", {"PATH": SEARCH_PATH}),
    ],
)
def test_the_service_gets_the_helper_folder_that_is_set_at_the_install(
    made_up_home, monkeypatch, systemd, launchd, value, variables
):
    monkeypatch.setenv("PATH", SEARCH_PATH)
    monkeypatch.setenv("JARVIA_HOME", value)

    monkeypatch.setattr("sys.platform", "linux")
    system_autostart(systemd.run).install()
    monkeypatch.setattr("sys.platform", "darwin")
    system_autostart(launchd.run).install()

    unit = read_unit(made_up_home / ".config" / "systemd" / "user" / "jarvia.service")
    assert unit["Service"]["Environment"] == " ".join(
        f'"{name}={text}"' for name, text in variables.items()
    )
    agent_path = made_up_home / "Library" / "LaunchAgents" / "io.github.jarvia.plist"
    assert plistlib.loads(agent_path.read_bytes())["EnvironmentVariables"] == variables


def test_the_service_starts_the_launcher_of_an_installed_copy(
    made_up_home, monkeypatch, systemd, launchd
):
    install_folder = made_up_home / "jarvia-helper" / "install"
    install_folder.mkdir(parents=True)
    launcher = install_folder / "launcher.sh"
    launcher.touch()
    (install_folder / "current").symlink_to("versions/0123456789")

    monkeypatch.setattr("sys.platform", "linux")
    system_autostart(systemd.run).install()
    monkeypatch.setattr("sys.platform", "darwin")
    system_autostart(launchd.run).install()

    unit = read_unit(made_up_home / ".config" / "systemd" / "user" / "jarvia.service")
    assert unit["Service"]["ExecStart"] == f'"/bin/sh" "{launcher}"'
    agent_path = made_up_home / "Library" / "LaunchAgents" / "io.github.jarvia.plist"
    agent = plistlib.loads(agent_path.read_bytes())
    assert agent["ProgramArguments"] == ["/bin/sh", str(launcher)]


def test_a_restart_is_one_command_to_the_service_manager(linux, systemd, macos, launchd):
    linux.restart()
    macos.restart()

    assert systemd.commands == [RESTART]
    assert launchd.commands == [["launchctl", "kickstart", "-k", "gui/501/io.github.jarvia"]]


def test_uninstall_works_with_a_wrong_helper_folder(monkeypatch, systemd):
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setenv("JARVIA_HOME", "made-up/helper")

    system_autostart(systemd.run).uninstall()


def test_another_system_is_not_supported(monkeypatch, systemd):
    monkeypatch.setattr("sys.platform", "win32")

    with pytest.raises(
        UnsupportedSystem, match="^Starting at login is not supported on this system yet\\.$"
    ):
        system_autostart(systemd.run)


def test_run_system_command_returns_the_output_and_the_code():
    script = "import sys; print('out'); print('problem', file=sys.stderr); sys.exit(3)"

    completed = run_system_command([sys.executable, "-c", script])

    assert (completed.returncode, completed.stdout, completed.stderr) == (3, "out\n", "problem\n")


def test_the_command_of_the_service_exists():
    """The service starts `python -m jarvia`, so the package must be runnable."""
    completed = run_system_command([sys.executable, "-m", "jarvia", "run", "--help"])

    assert completed.returncode == 0
    assert "usage: jarvia run" in completed.stdout

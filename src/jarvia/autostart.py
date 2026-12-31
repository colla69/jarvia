"""Starting Jarvia when the owner logs in: a systemd user service on Linux, a launch agent on macOS.

Everything here belongs to the owner's account, so nothing needs `sudo`.
"""

import os
import plistlib
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvia.config import EXIT_CONFIG_ERROR, user_settings_folder
from jarvia.helper import HELPER_FOLDER_VARIABLE, HelperError
from jarvia.update.layout import installed_layout

UNIT_NAME = "jarvia.service"
AGENT_LABEL = "io.github.jarvia"
JARVIA_ARGUMENTS = ("-m", "jarvia", "run")
AGENT_STOP_ATTEMPTS = 50
SECONDS_BETWEEN_STOP_CHECKS = 0.2

RunCommand = Callable[[list[str]], subprocess.CompletedProcess[str]]


class AutostartError(Exception):
    """The message is one line for the owner."""


class UnsupportedSystem(AutostartError):
    def __init__(self) -> None:
        super().__init__("Starting at login is not supported on this system yet.")


@dataclass(frozen=True)
class AutostartStatus:
    is_installed: bool
    is_running: bool


class Autostart(Protocol):
    def install(self) -> None:
        """Start Jarvia now and at each login. If it is installed, write it anew and restart it."""

    def restart(self) -> None:
        """Restart the installed service, for example after an update."""

    def uninstall(self) -> None: ...

    def status(self) -> AutostartStatus: ...


def run_system_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False
    )


def system_autostart(run_command: RunCommand = run_system_command) -> Autostart:
    """The way to start at login on this system. Raise `UnsupportedSystem` if there is none."""
    start_command = _start_command()
    environment = _environment_of_the_service()
    if sys.platform == "linux":
        unit_path = user_settings_folder() / "systemd" / "user" / UNIT_NAME
        return SystemdAutostart(unit_path, start_command, environment, run_command)
    if sys.platform == "darwin":
        plist_path = Path.home() / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"
        return LaunchAgentAutostart(
            plist_path, start_command, environment, os.getuid(), run_command
        )
    raise UnsupportedSystem()


def _start_command() -> list[str]:
    """The launcher of the installed copy, or this Python when there is no such copy."""
    try:
        layout = installed_layout()
    except HelperError:
        # `service uninstall` must work also when JARVIA_HOME is wrong.
        return [sys.executable, *JARVIA_ARGUMENTS]
    if layout.is_installed():
        return ["/bin/sh", str(layout.launcher)]
    return [sys.executable, *JARVIA_ARGUMENTS]


def _environment_of_the_service() -> dict[str, str]:
    """The variables that make the service behave as `jarvia run` in the terminal of the install.

    A service gets a short PATH, on macOS always, and would not find `claude` and `gh`.
    """
    environment = {"PATH": os.environ.get("PATH", os.defpath)}
    chosen_helper_folder = os.environ.get(HELPER_FOLDER_VARIABLE)
    if chosen_helper_folder:
        environment[HELPER_FOLDER_VARIABLE] = chosen_helper_folder
    return environment


# RestartPreventExitStatus: a wrong config shows its error in a dialog. A restart would show it
# again every few seconds, and only the owner can correct the config.
# KillMode: the sessions that Jarvia opened run on after it ends. By default, systemd would
# end them together with Jarvia.
_UNIT_TEMPLATE = """\
[Unit]
Description=Jarvia
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart={start_command}
Environment={environment}
Restart=on-failure
RestartSec=5
RestartPreventExitStatus={config_error}
KillMode=process

[Install]
WantedBy=graphical-session.target
"""


class SystemdAutostart:
    def __init__(
        self,
        unit_path: Path,
        start_command: Sequence[str],
        environment: Mapping[str, str],
        run_command: RunCommand,
    ) -> None:
        self._unit_path = unit_path
        self._start_command = start_command
        self._environment = environment
        self._run_command = run_command

    def install(self) -> None:
        was_installed = self._unit_path.exists()
        self._unit_path.parent.mkdir(parents=True, exist_ok=True)
        self._unit_path.write_text(self._unit(), encoding="utf-8")
        self._systemctl("daemon-reload")
        if was_installed:
            # `enable --now` leaves a running service as it is, with the old command.
            self._systemctl("enable", UNIT_NAME)
            self._systemctl("restart", UNIT_NAME)
        else:
            self._systemctl("enable", "--now", UNIT_NAME)

    def restart(self) -> None:
        self._systemctl("restart", UNIT_NAME)

    def uninstall(self) -> None:
        if not self._unit_path.exists():
            return
        self._systemctl("disable", "--now", UNIT_NAME)
        self._unit_path.unlink()
        self._systemctl("daemon-reload")

    def status(self) -> AutostartStatus:
        enabled = self._run_command(_systemctl_command("is-enabled", UNIT_NAME))
        active = self._run_command(_systemctl_command("is-active", UNIT_NAME))
        # Both exit with an error code for a plain "no". Only without systemd is there no answer.
        active_state = active.stdout.strip()
        if not active_state:
            raise _command_error(active)
        return AutostartStatus(
            is_installed=enabled.returncode == 0, is_running=active_state == "active"
        )

    def _unit(self) -> str:
        return _UNIT_TEMPLATE.format(
            start_command=" ".join(map(_quoted_for_systemd, self._start_command)),
            environment=" ".join(
                _quoted_for_systemd(f"{name}={text}") for name, text in self._environment.items()
            ),
            config_error=EXIT_CONFIG_ERROR,
        )

    def _systemctl(self, *arguments: str) -> None:
        _run_checked(self._run_command, _systemctl_command(*arguments))


def _systemctl_command(*arguments: str) -> list[str]:
    return ["systemctl", "--user", *arguments]


def _quoted_for_systemd(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


class LaunchAgentAutostart:
    def __init__(
        self,
        plist_path: Path,
        start_command: Sequence[str],
        environment: Mapping[str, str],
        user_id: int,
        run_command: RunCommand,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._plist_path = plist_path
        self._start_command = start_command
        self._environment = environment
        self._domain = f"gui/{user_id}"
        self._target = f"{self._domain}/{AGENT_LABEL}"
        self._run_command = run_command
        self._sleep = sleep

    def install(self) -> None:
        self._unload()
        self._plist_path.parent.mkdir(parents=True, exist_ok=True)
        self._plist_path.write_bytes(plistlib.dumps(self._agent()))
        self._launchctl("bootstrap", self._domain, str(self._plist_path))

    def restart(self) -> None:
        # launchd stops and starts by itself, so this also works when Jarvia runs this command.
        self._launchctl("kickstart", "-k", self._target)

    def uninstall(self) -> None:
        self._unload()
        self._plist_path.unlink(missing_ok=True)

    def status(self) -> AutostartStatus:
        lines = self._print_agent().stdout.splitlines()
        return AutostartStatus(
            is_installed=self._plist_path.exists(),
            is_running="state = running" in [line.strip() for line in lines],
        )

    def _agent(self) -> dict[str, object]:
        return {
            "Label": AGENT_LABEL,
            "ProgramArguments": list(self._start_command),
            "EnvironmentVariables": dict(self._environment),
            "RunAtLoad": True,
            "KeepAlive": {"Crashed": True},
        }

    def _unload(self) -> None:
        if not self._is_loaded():
            return
        bootout = self._run_command(["launchctl", "bootout", self._target])
        # The manual does not say whether `bootout` waits for the end of the agent, or fails
        # while the agent is still ending. A new one cannot be loaded before the old one is
        # gone, so only that counts.
        for _ in range(AGENT_STOP_ATTEMPTS):
            if not self._is_loaded():
                return
            self._sleep(SECONDS_BETWEEN_STOP_CHECKS)
        if bootout.returncode != 0:
            raise _command_error(bootout)
        raise AutostartError("The running Jarvia did not stop in time. Try again in a moment.")

    def _is_loaded(self) -> bool:
        return self._print_agent().returncode == 0

    def _print_agent(self) -> subprocess.CompletedProcess[str]:
        return self._run_command(["launchctl", "print", self._target])

    def _launchctl(self, *arguments: str) -> None:
        _run_checked(self._run_command, ["launchctl", *arguments])


def _run_checked(run_command: RunCommand, command: list[str]) -> None:
    completed = run_command(command)
    if completed.returncode != 0:
        raise _command_error(completed)


def _command_error(completed: subprocess.CompletedProcess[str]) -> AutostartError:
    problem = " ".join(completed.stderr.split())
    command = " ".join(completed.args)
    return AutostartError(problem or f"{command} failed with code {completed.returncode}.")

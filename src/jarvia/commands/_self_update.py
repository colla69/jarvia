"""Connects the `UpdateWatcher` of `jarvia run` to the installed copy and to the service."""

import contextlib
import threading
from collections.abc import Iterator

from jarvia.autostart import AutostartError, system_autostart
from jarvia.ports import Speaker
from jarvia.settings.update import UpdateConfig
from jarvia.update import UpdateError
from jarvia.update.builder import Builder, run_command
from jarvia.update.layout import Layout, installed_layout, running_version
from jarvia.update.switch import switch_to
from jarvia.update.watcher import NewVersion, OwnerActivity, UpdateWatcher
from jarvia.voice.engine_build import wheels_folder

SECONDS_PER_MINUTE = 60


@contextlib.contextmanager
def updating_by_itself(
    config: UpdateConfig, speaker: Speaker, speaking: threading.Lock, activity: OwnerActivity
) -> Iterator[None]:
    """Watch for updates during the `with` block, if this process is the installed copy.

    A Jarvia that runs from a working folder, or with `automatic = false`, never updates itself.
    Each round also makes sure that the service runs, because only the service can restart it.
    """
    layout = installed_layout()
    running_name = running_version(layout)
    if not config.automatic or running_name is None or not layout.is_installed():
        yield
        return
    builder = Builder(layout, config.repository, config.branch, wheels_folder(), run_command)
    watcher = UpdateWatcher(
        lambda: _build_newest_version(layout, builder, running_name),
        lambda new_version: _switch_and_restart(layout, new_version),
        speaker,
        speaking,
        activity,
        layout.news,
        config.check_every_minutes * SECONDS_PER_MINUTE,
    )
    watcher.start()
    try:
        yield
    finally:
        watcher.stop()


def _build_newest_version(layout: Layout, builder: Builder, running_name: str) -> NewVersion | None:
    _require_running_service()
    with layout.locked():
        new_name = builder.build_newest()
        if new_name == running_name:
            return None
        subject_lines = builder.new_subject_lines(running_name, new_name)
    return NewVersion(new_name, tuple(subject_lines))


def _require_running_service() -> None:
    """Raise `UpdateError` when the owner started this Jarvia by hand.

    Restarting a stopped service starts it. The new version would find this Jarvia and end at
    once, and after two such starts the launcher would take a good version for a broken one.
    """
    try:
        is_running = system_autostart().status().is_running
    except AutostartError as error:
        raise UpdateError(str(error)) from error
    if not is_running:
        raise UpdateError("This Jarvia does not run as the service, so it does not update itself.")


def _switch_and_restart(layout: Layout, new_version: NewVersion) -> None:
    with layout.locked():
        switch_to(layout, new_version.name)
    # launchd and systemd stop this process and start the launcher, which starts `current`.
    system_autostart().restart()

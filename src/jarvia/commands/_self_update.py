"""Connects the `UpdateWatcher` of `jarvia run` to the installed copy and to the service."""

import contextlib
import threading
from collections.abc import Iterator

from jarvia.autostart import system_autostart
from jarvia.ports import Speaker
from jarvia.settings.update import UpdateConfig
from jarvia.update.builder import Builder
from jarvia.update.layout import Layout, installed_layout, running_version
from jarvia.update.switch import switch_to
from jarvia.update.watcher import NewVersion, OwnerActivity, UpdateWatcher

SECONDS_PER_MINUTE = 60


@contextlib.contextmanager
def updating_by_itself(
    config: UpdateConfig, speaker: Speaker, speaking: threading.Lock, activity: OwnerActivity
) -> Iterator[None]:
    """Watch for updates during the `with` block, if this process is the installed copy.

    A Jarvia that runs from a working folder, or with `automatic = false`, never updates itself.
    """
    layout = installed_layout()
    running_name = running_version(layout)
    if not config.automatic or running_name is None or not layout.is_installed():
        yield
        return
    builder = Builder(layout, config.repository, config.branch)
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
    with layout.locked():
        new_name = builder.build_newest()
        if new_name == running_name:
            return None
        subject_lines = builder.new_subject_lines(running_name, new_name)
    return NewVersion(new_name, tuple(subject_lines))


def _switch_and_restart(layout: Layout, new_version: NewVersion) -> None:
    with layout.locked():
        switch_to(layout, new_version.name)
    # launchd and systemd stop this process and start the launcher, which starts `current`.
    system_autostart().restart()

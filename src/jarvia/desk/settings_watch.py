"""Notices a changed settings file while `jarvia run` runs, so that no restart is needed."""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from jarvia.config import Config, ConfigError, load_config

CHECK_EVERY_SECONDS = 2.0

logger = logging.getLogger(__name__)


class SettingsWatcher:
    """Reads the modification time of the settings file every few seconds.

    When the time changed, the watcher loads the file. Settings that load go to `on_changed`.
    A file that does not load, such as a half-written one, goes to `on_problem` once, and the
    old settings stay. A missing file changes nothing. The watcher only reads the time: it
    opens no port and uses no library for file events.

    Example:
        watcher = SettingsWatcher(config_path, headset.use_config, window.report_note)
        watcher.start()
    """

    def __init__(
        self,
        config_path: Path,
        on_changed: Callable[[Config], None],
        on_problem: Callable[[str], None],
        load: Callable[[Path], Config] = load_config,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config_path = config_path
        self._on_changed = on_changed
        self._on_problem = on_problem
        self._load = load
        self._sleep = sleep
        self._last_seen_time = self._modification_time()
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="settings-watch", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    def check(self) -> None:
        """One round: load the file if its modification time changed since the last round."""
        modification_time = self._modification_time()
        if modification_time is None or modification_time == self._last_seen_time:
            return
        self._last_seen_time = modification_time
        try:
            new_config = self._load(self._config_path)
        except ConfigError as error:
            self._on_problem(str(error))
            return
        self._on_changed(new_config)

    def _watch(self) -> None:
        while not self._stopped.is_set():
            self._sleep(CHECK_EVERY_SECONDS)
            if self._stopped.is_set():
                return
            try:
                self.check()
            except Exception:
                # A bug in one round must not end the watching for the rest of the run.
                logger.exception("settings_check_failed")

    def _modification_time(self) -> int | None:
        try:
            return self._config_path.stat().st_mtime_ns
        except OSError:
            return None

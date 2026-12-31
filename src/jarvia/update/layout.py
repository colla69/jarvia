"""Knows where the parts of the installed copy live, and what its marker files say.

Everything is in one folder inside the helper folder, called the data folder here.
`launcher.sh` uses the same names, because it must work without any Python.
"""

import contextlib
import fcntl
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from jarvia.helper import INSTALL_FOLDER_NAME, helper_folder
from jarvia.update import UpdateError

# The beginning of a commit's id names its version.
VERSION_NAME_LENGTH = 10


@dataclass(frozen=True)
class NewestVersion:
    """What the last look at the repository found."""

    name: str
    checked_at: datetime


@dataclass(frozen=True)
class Layout:
    data_folder: Path

    @property
    def source(self) -> Path:
        return self.data_folder / "source"

    @property
    def versions(self) -> Path:
        return self.data_folder / "versions"

    @property
    def current(self) -> Path:
        return self.data_folder / "current"

    @property
    def previous(self) -> Path:
        return self.data_folder / "previous"

    @property
    def launcher(self) -> Path:
        return self.data_folder / "launcher.sh"

    @property
    def rolled_back(self) -> Path:
        """The launcher writes the name of a version that did not start into this file."""
        return self.data_folder / "rolled-back"

    @property
    def news(self) -> Path:
        """What changed. The running Jarvia writes it before it restarts into a new version."""
        return self.data_folder / "news"

    @property
    def _failed(self) -> Path:
        return self.versions / "failed.txt"

    @property
    def _newest(self) -> Path:
        return self.data_folder / "newest"

    def is_installed(self) -> bool:
        return self.current.is_symlink() and self.launcher.is_file()

    def version_folder(self, name: str) -> Path:
        return self.versions / name

    def built_marker(self, name: str) -> Path:
        """Exists only when the version is complete and passed its self-check."""
        return self.version_folder(name) / "built"

    def is_built(self, name: str) -> bool:
        return self.built_marker(name).is_file()

    def healthy_marker(self, name: str) -> Path:
        """Exists only when the version showed its tray icon or its window once."""
        return self.version_folder(name) / "healthy"

    def is_healthy(self, name: str) -> bool:
        return self.healthy_marker(name).is_file()

    def failed_names(self) -> set[str]:
        """The versions that did not pass their self-check or did not start."""
        # The launcher may have gone back a moment ago, before any Jarvia read its file.
        return {*_lines(self._failed), *_lines(self.rolled_back)}

    def add_failed(self, name: str) -> None:
        if name in _lines(self._failed):
            return
        with self._failed.open("a", encoding="utf-8") as failed_file:
            failed_file.write(f"{name}\n")

    def newest_version(self) -> NewestVersion | None:
        names = _lines(self._newest)
        if not names:
            return None
        return NewestVersion(names[0], datetime.fromtimestamp(self._newest.stat().st_mtime))

    def record_newest(self, name: str) -> None:
        self._newest.write_text(f"{name}\n", encoding="utf-8")

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        """Keep a second update out during the `with` block, or it would remove half a build."""
        self.data_folder.mkdir(parents=True, exist_ok=True)
        with (self.data_folder / "lock").open("w") as lock_file:
            try:
                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise UpdateError("Another update is running.") from error
            yield


def installed_layout() -> Layout:
    """The data folder of this user. It does not have to exist. May raise `HelperError`."""
    return Layout(helper_folder() / INSTALL_FOLDER_NAME)


def linked_version(link: Path) -> str | None:
    """The name of the version that `current` or `previous` points to."""
    return link.readlink().name if link.is_symlink() else None


def running_version(layout: Layout) -> str | None:
    """The version that this process belongs to, or None when it runs from a working folder."""
    version_folder = Path(sys.prefix).resolve().parent
    is_managed = version_folder.parent == layout.versions.resolve()
    return version_folder.name if is_managed else None


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").split()
    except FileNotFoundError:
        return []

"""The switch to a new version, and what a version does at its start so that the way back works."""

import os
import shutil
from importlib import resources
from pathlib import Path

from jarvia.notices import INBOX_FOLDER_NAME, write_notice
from jarvia.update.layout import Layout, linked_version

NEWEST_VERSIONS_TO_KEEP = 3
LAUNCHER_TEMPLATE_NAME = "launcher.sh"


def switch_to(layout: Layout, name: str) -> None:
    """Make this version the one that the launcher starts, and remove versions nobody needs."""
    old_name = linked_version(layout.current)
    if old_name == name:
        return
    if old_name is not None and not _previous_is_safer_than(layout, old_name):
        _point(layout, layout.previous, old_name)
    _point(layout, layout.current, name)
    _remove_old_versions(layout)


def _previous_is_safer_than(layout: Layout, old_name: str) -> bool:
    """Say whether `previous` is known to start and the version that is replaced now is not."""
    previous_name = linked_version(layout.previous)
    return (
        previous_name is not None
        and layout.is_healthy(previous_name)
        and not layout.is_healthy(old_name)
    )


def write_launcher(layout: Layout) -> None:
    template = resources.files("jarvia.update") / LAUNCHER_TEMPLATE_NAME
    # A shell may be reading the old file, so the new one takes its place in one step.
    unfinished_path = layout.launcher.with_suffix(".tmp")
    unfinished_path.write_bytes(template.read_bytes())
    unfinished_path.chmod(0o755)
    unfinished_path.replace(layout.launcher)


def mark_healthy(layout: Layout, name: str) -> None:
    """Tell the launcher that this version starts, so that it stays."""
    layout.healthy_marker(name).touch()


def report_rollback(layout: Layout, helper_folder: Path) -> None:
    """If the launcher went back to an older version, let Jarvia say so once."""
    try:
        failed_name = layout.rolled_back.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return
    layout.add_failed(failed_name)
    write_notice(
        helper_folder / INBOX_FOLDER_NAME,
        f"The update to {failed_name} did not start, so I went back to the version before.",
    )
    layout.rolled_back.unlink()


def _point(layout: Layout, link: Path, name: str) -> None:
    """Rename a new link over the old one, so there is never a moment without a link."""
    new_link = link.with_name(f"{link.name}.new")
    new_link.unlink(missing_ok=True)
    new_link.symlink_to(layout.version_folder(name).relative_to(layout.data_folder))
    os.replace(new_link, link)


def _remove_old_versions(layout: Layout) -> None:
    names = [folder.name for folder in layout.versions.iterdir() if folder.is_dir()]
    built_names = sorted(
        filter(layout.is_built, names),
        key=lambda name: layout.built_marker(name).stat().st_mtime_ns,
        reverse=True,
    )
    kept_names = {
        *built_names[:NEWEST_VERSIONS_TO_KEEP],
        linked_version(layout.current),
        linked_version(layout.previous),
    }
    for name in set(names) - kept_names:
        # A folder that cannot be removed only takes space, and the next switch tries again.
        shutil.rmtree(layout.version_folder(name), ignore_errors=True)

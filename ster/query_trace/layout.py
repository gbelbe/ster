"""Where query traces live: ``<folder>/YYYY/MM/DD/run-<id>.jsonl``, one file per run.

Days are UTC, as the events' own timestamps are. A run's file is chosen when it starts and
never moves, so a run that crosses midnight stays whole. Files written before day folders
existed sit directly in the folder; they are still found, and :func:`migrate_flat` moves them.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

_ENCODING: Final = "utf-8"
_RUN_FILES: Final = "run-*.jsonl"
_GITIGNORE: Final = ".gitignore"
_IGNORE_ALL: Final = "# query traces are local diagnostics, not project history\n*\n"


def day_dir(directory: Path, timestamp: str) -> Path:
    """The folder for a run that started at *timestamp* (an RFC 3339 string)."""
    moment = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(UTC)
    return directory / f"{moment.year:04d}" / f"{moment.month:02d}" / f"{moment.day:02d}"


def trace_root(journal: Path) -> Path:
    """The trace folder a run journal belongs to: the answers and exports live there, not in its day folder."""
    day = journal.parent
    names = (day.parent.parent.name, day.parent.name, day.name)
    if all(name.isdigit() for name in names) and len(names[0]) == 4:  # noqa: PLR2004 - a year
        return day.parent.parent.parent
    return day


def run_files(directory: Path) -> list[Path]:
    """Every run journal under *directory*, in day folders or loose, sorted by path."""
    if not directory.is_dir():
        return []
    return sorted(directory.rglob(_RUN_FILES))


def migrate_flat(directory: Path) -> int:
    """Move loose run journals into the day folder of their last write; how many moved.

    A file that already has a namesake in its day folder is left where it is rather than
    overwritten.
    """
    moved = 0
    if not directory.is_dir():
        return moved
    for path in directory.glob(_RUN_FILES):
        try:
            target_dir = day_dir(
                directory, datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
            )
            target = target_dir / path.name
            if target.exists():
                continue
            target_dir.mkdir(parents=True, exist_ok=True)
            os.replace(path, target)
            moved += 1
        except OSError:
            continue
    return moved


def ensure_gitignore(directory: Path) -> None:
    """Keep the folder out of git by ignoring everything in it, unless a file is already there."""
    target = directory / _GITIGNORE
    try:
        if target.exists():
            return
        directory.mkdir(parents=True, exist_ok=True)
        target.write_text(_IGNORE_ALL, encoding=_ENCODING)
    except OSError:
        pass

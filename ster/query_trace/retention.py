"""Keeping the trace folder to a number of days and a size: the oldest whole days go first.

The same rule as log rotation: bounded by age and by total size, whichever bites first, and
by deleting whole old units rather than editing one. Today's folder is never deleted, so a
cap smaller than a busy day cannot stop recording.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final

DEFAULT_DAYS: Final = 30
DEFAULT_MAX_MB: Final = 100
_MB: Final = 1024 * 1024
_ENV_DAYS: Final = "STER_QUERY_TRACE_RETENTION_DAYS"
_ENV_MAX_MB: Final = "STER_QUERY_TRACE_MAX_MB"


@dataclass(frozen=True)
class Policy:
    days: int = DEFAULT_DAYS
    max_bytes: int = DEFAULT_MAX_MB * _MB


def _positive_int(raw: str | None, default: int) -> int:
    try:
        value = int(raw) if raw is not None else default
    except ValueError:
        return default
    return value if value >= 1 else default


def policy_from_environment(env: Mapping[str, str] | None = None) -> Policy:
    """The limits named in the environment, else the defaults; a bad value is ignored."""
    env = os.environ if env is None else env
    return Policy(
        days=_positive_int(env.get(_ENV_DAYS), DEFAULT_DAYS),
        max_bytes=_positive_int(env.get(_ENV_MAX_MB), DEFAULT_MAX_MB) * _MB,
    )


def _day_folders(directory: Path) -> list[tuple[date, Path]]:
    """Every ``YYYY/MM/DD`` folder under *directory*, oldest first."""
    found: list[tuple[date, Path]] = []
    for path in directory.glob("*/*/*"):
        try:
            if path.is_dir():
                found.append(
                    (
                        date(int(path.parent.parent.name), int(path.parent.name), int(path.name)),
                        path,
                    )
                )
        except ValueError:
            continue
    return sorted(found)


def _size(folder: Path) -> int:
    total = 0
    for path in folder.rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def _remove(folder: Path) -> bool:
    shutil.rmtree(folder, ignore_errors=True)
    for parent in (folder.parent, folder.parent.parent):
        try:
            parent.rmdir()  # only succeeds when empty
        except OSError:
            break
    return not folder.exists()


def prune(directory: Path, policy: Policy, today: date) -> list[Path]:
    """Delete day folders older than the policy allows, then the oldest until it fits; those deleted."""
    if not directory.is_dir():
        return []
    oldest_kept = today - timedelta(days=policy.days - 1)
    days = _day_folders(directory)
    sizes = {folder: _size(folder) for _day, folder in days}
    deleted: list[Path] = []
    for day, folder in days:
        too_old = day < oldest_kept
        too_big = sum(sizes.values()) > policy.max_bytes
        if day >= today or not (too_old or too_big):
            continue
        if _remove(folder):
            deleted.append(folder)
            sizes.pop(folder)
    return deleted

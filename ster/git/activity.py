"""The git history as a front-end's file-activity source: the adapter of :class:`~ster.core.ports.FileActivity`."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class GitActivity:
    """Edit activity read from ``git log``; the git manager is imported when it is asked."""

    def of(self, path: Path) -> dict[str, Any] | None:
        from .manager import file_activity  # noqa: PLC0415

        return file_activity(path)

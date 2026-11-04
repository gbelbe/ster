"""The file's edit activity the TUI shows, behind the :class:`~ster.core.ports.FileActivity` port.

The TUI depends on the port only. The composition root installs the real source with :func:`install`; until
then :func:`current` answers with one that knows nothing, so the overview shows no activity instead of failing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.ports import FileActivity


class NoActivity:
    """A history that knows nothing: no file has any activity."""

    def of(self, _path: Path) -> dict[str, Any] | None:
        return None


_installed: FileActivity | None = None


def install(activity: FileActivity | None) -> None:
    """Make *activity* the one the TUI asks; None goes back to knowing nothing."""
    global _installed  # noqa: PLW0603
    _installed = activity


def current() -> FileActivity:
    """The installed source, or one that knows nothing."""
    return _installed if _installed is not None else NoActivity()

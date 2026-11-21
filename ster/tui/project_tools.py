"""The housekeeping the TUI offers on the open file, behind the :class:`~ster.core.ports.ProjectTools` port.

The TUI depends on the port only. The composition root installs the real tools with :func:`install`; until then
:func:`current` answers with ones that say they are not available, so a menu entry reports it instead of failing.
"""

from __future__ import annotations

from pathlib import Path

from ..core.ports import ProjectTools

NOT_INSTALLED = "This is not available here."


class NoProjectTools:
    """Tools that do nothing and say so."""

    def save_copy(self, source: Path, destination: Path) -> str:
        raise ValueError(NOT_INSTALLED)

    def clear_saved_graphs(self) -> str:
        raise ValueError(NOT_INSTALLED)

    def create_ci_workflow(self, folder: Path) -> str:
        raise ValueError(NOT_INSTALLED)


_installed: ProjectTools | None = None


def install(tools: ProjectTools | None) -> None:
    """Make *tools* the ones the TUI uses; None goes back to tools that are not available."""
    global _installed  # noqa: PLW0603
    _installed = tools


def current() -> ProjectTools:
    """The installed tools, or ones that are not available."""
    return _installed if _installed is not None else NoProjectTools()

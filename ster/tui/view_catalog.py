"""The view catalog the TUI talks to, behind the :class:`~ster.core.ports.ViewCatalog` port.

The TUI depends on the port only. The composition root installs the real catalog with :func:`install`; until
then :func:`current` answers with one that has no views, so a front-end started without viz (a test, an embedding,
an install with no tool) offers none instead of failing.
"""

from __future__ import annotations

from typing import Any

from ..core.ports import ViewCatalog


class NoViews:
    """A catalog with no views: nothing to draw, nothing reached, nowhere to open."""

    def names(self) -> list[str]:
        return []

    def count(self, _view: str, _graph: Any, _result: Any) -> int:
        return 0

    def has_any(self, _view: str, _graph: Any) -> bool:
        return False

    def reaches(self, _view: str, _graph: Any, _uri: str) -> bool:
        return False

    def url(self, _view: str, _sparql: str, _focus: str | None = None) -> str:
        return ""


_installed: ViewCatalog | None = None


def install(catalog: ViewCatalog | None) -> None:
    """Make *catalog* the one the TUI uses; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = catalog


def current() -> ViewCatalog:
    """The installed catalog, or one with no views."""
    return _installed if _installed is not None else NoViews()

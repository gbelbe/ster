"""The interactive editor the commands open, behind the :class:`~ster.core.ports.EditorLauncher` port.

The commands depend on the port only. The composition root installs the real editor with :func:`install`;
until then :func:`current` answers with one that says no editor is installed, so the commands run where
there is none (a web server, a script) and only the ones that need a screen refuse.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.ports import EditorLauncher
from ..model import Taxonomy

NOT_INSTALLED = "no interactive editor is installed: the composition root installs one."


class NoEditor:
    """An editor that is not there: every way of opening it says so."""

    def open_file(
        self,
        _path: Path | None,
        _source: str | None = None,
        _lang: str = "en",
        _context: list[Path] | None = None,
    ) -> Taxonomy | None:
        raise RuntimeError(NOT_INSTALLED)

    def open_endpoint(self, _source: Any, _lang: str = "en") -> None:
        raise RuntimeError(NOT_INSTALLED)

    def open_history(self, _history: Any) -> None:
        raise RuntimeError(NOT_INSTALLED)


_installed: EditorLauncher | None = None


def install(editor: EditorLauncher | None) -> None:
    """Make *editor* the one the commands open; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = editor


def current() -> EditorLauncher:
    """The installed editor, or one that refuses."""
    return _installed if _installed is not None else NoEditor()

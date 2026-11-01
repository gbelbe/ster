"""The taxonomy repository the TUI talks to, behind the :class:`~ster.core.ports.TaxonomyRepository` port.

The TUI reads and writes the file it edits through the port only. The composition root installs the real repository
with :func:`install`; until then :func:`current` answers with one that refuses, because a front-end that believed a
save had landed when nothing was installed would lose the edit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.ports import TaxonomyRepository
from ..model import Taxonomy

NOT_INSTALLED = "no taxonomy repository is installed: the composition root installs one."


class NoRepository:
    """A repository that is not there: it holds nothing and cannot be written to, and says so."""

    def load(self, *_args: Any, **_options: Any) -> Taxonomy:
        raise RuntimeError(NOT_INSTALLED)

    def save(self, _taxonomy: Taxonomy, _path: Path) -> None:
        raise RuntimeError(NOT_INSTALLED)


_installed: TaxonomyRepository | None = None


def install(repository: TaxonomyRepository | None) -> None:
    """Make *repository* the one the TUI uses; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = repository


def current() -> TaxonomyRepository:
    """The installed repository, or one that refuses."""
    return _installed if _installed is not None else NoRepository()

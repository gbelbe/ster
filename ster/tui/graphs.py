"""The graph builder the TUI talks to, behind the :class:`~ster.core.ports.TaxonomyGraphs` port.

Like :mod:`ster.tui.repository`: the composition root installs the real one with :func:`install`, and until then
:func:`current` answers with one that refuses, so a front-end never shows a graph that was not built.
"""

from __future__ import annotations

from typing import Any

from ..core.ports import TaxonomyGraphs
from ..model import Taxonomy

NOT_INSTALLED = "no graph builder is installed: the composition root installs one."


class NoGraphs:
    """A graph builder that is not there: it builds nothing, and says so."""

    def graph(self, _taxonomy: Taxonomy) -> Any:
        raise RuntimeError(NOT_INSTALLED)

    def full_graph(self, _taxonomy: Taxonomy) -> Any:
        raise RuntimeError(NOT_INSTALLED)


_installed: TaxonomyGraphs | None = None


def install(graphs: TaxonomyGraphs | None) -> None:
    """Make *graphs* the builder the TUI uses; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = graphs


def current() -> TaxonomyGraphs:
    """The installed graph builder, or one that refuses."""
    return _installed if _installed is not None else NoGraphs()

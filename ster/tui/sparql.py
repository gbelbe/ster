"""The SPARQL engine the TUI's query screen runs queries on, behind one port.

The TUI depends on :class:`SparqlRunner` only; it names no module of the engine. The composition root installs the
real one with :func:`install` (``ster.sparql_runner``); until then :func:`current` answers every query with an error
that says no engine is installed, so a screen never shows a result that was not computed.
"""

from __future__ import annotations

from typing import Any, Protocol

from ster.sparql_types import QueryResult

NOT_INSTALLED = "no SPARQL engine is installed: the composition root installs one."


class SparqlRunner(Protocol):  # noqa: V102  # the SPARQL engine implements it
    """Runs a SPARQL query on a graph and normalises the answer."""

    def run(self, graph: Any, sparql: str) -> QueryResult: ...  # noqa: V105  # the SPARQL engine implements it


class NoSparql:
    """An engine that is not there: every query is answered with why not."""

    def run(self, _graph: Any, _sparql: str) -> QueryResult:
        return QueryResult(columns=[], rows=[], error=NOT_INSTALLED)


_installed: SparqlRunner | None = None


def install(runner: SparqlRunner | None) -> None:
    """Make *runner* the engine the TUI uses; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = runner


def current() -> SparqlRunner:
    """The installed engine, or one that answers every query with why not."""
    return _installed if _installed is not None else NoSparql()

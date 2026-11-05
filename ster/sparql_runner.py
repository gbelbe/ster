"""The SPARQL engine as the TUI's :class:`~ster.tui.sparql.SparqlRunner`: a query run on a graph, normalised."""

from __future__ import annotations

from typing import Any

from .sparql_types import QueryResult


class GraphQueryRunner:
    """The installed engine: ``ster.sparql_query`` runs the query, imported when the first one is asked."""

    def run(self, graph: Any, sparql: str) -> QueryResult:
        from .sparql_query import run_query_on_graph  # noqa: PLC0415  # rdflib is heavy to import

        return run_query_on_graph(graph, sparql)

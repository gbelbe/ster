"""Where the graph in this session came from: a file, or a SPARQL endpoint read at some moment.

Query traces and the agent's history belong to one graph. Two graphs (a ``.ttl`` and an endpoint, or two
endpoints) must not share them, and a trace must say which graph it asked, since the same endpoint holds
different data on different days. The session sets its origin once the graph is loaded; the trace recorder and
:func:`ster.project.session_home` read it. A session with no origin set is a file session.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

ENDPOINT: Final = "sparql_endpoint"
FILE: Final = "file"


@dataclass(frozen=True)
class EndpointScope:
    """Which part of which endpoint was read: the endpoint, a named graph or a query of the reader's own, and the
    key that names that scope (the saved copy and the session's folder are keyed by it)."""

    endpoint: str
    graph: str | None
    custom_query: bool
    key: str


@dataclass(frozen=True)
class GraphOrigin:
    """A graph read from a SPARQL endpoint: which scope, how much, and when.

    *fetched_at* is when the endpoint answered (a saved copy keeps its own time); *loaded_at* is when ster loaded
    it; *loaded_from* says whether that was a live fetch or the saved copy.
    """

    scope: EndpointScope
    fetched_at: datetime
    loaded_at: datetime
    triples: int
    truncated: bool
    limit: int | None
    loaded_from: str

    @property
    def key(self) -> str:
        return self.scope.key

    @property
    def endpoint(self) -> str:
        return self.scope.endpoint

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": ENDPOINT,
            "endpoint": self.scope.endpoint,
            "graph": self.scope.graph,
            "custom_query": self.scope.custom_query,
            "key": self.scope.key,
            "fetched_at": self.fetched_at.isoformat(),
            "loaded_at": self.loaded_at.isoformat(),
            "triples": self.triples,
            "truncated": self.truncated,
            "limit": self.limit,
            "loaded_from": self.loaded_from,
        }


_current: GraphOrigin | None = None


def set_origin(origin: GraphOrigin | None) -> None:
    """Record where the session's graph came from; None means a file."""
    global _current
    _current = origin


def current() -> GraphOrigin | None:
    """The endpoint the session's graph was read from, or None for a file session."""
    return _current


def payload() -> dict[str, Any]:
    """What a trace records about the graph it asked: ``{"graph_source": {...}}``."""
    return {"graph_source": _current.as_dict() if _current is not None else {"kind": FILE}}

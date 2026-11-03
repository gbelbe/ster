"""Where the rows of a SPARQL answer come from, behind one small interface.

``sparql_payload`` asks a :class:`GraphSource` for a window of rows and shapes what comes back; it does not know
whether the graph is in memory or at the other end of a connection. A source applies the window where that is
cheapest — slicing in memory for a local graph, a ``LIMIT``/``OFFSET`` for an endpoint — and says how many rows
there are in all only when it knows (``Page.total`` is None otherwise). A new kind of source is one class and one
line in :func:`source_of`; nothing above it changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from .query_shaping import Page, Window, slice_page

if TYPE_CHECKING:
    from .model import Taxonomy
    from .sparql_query import QueryResult


@dataclass(frozen=True)
class Answer:
    """What a source returns: the engine's *result* (for whoever draws a view of it) and the *page* asked for.

    For a local graph *result* holds every row; for a source that windows on its side it holds what was fetched.
    """

    result: QueryResult
    page: Page


class GraphSource(Protocol):
    """Runs a read-only query and returns one window of its rows. *window* None means every row.

    *live* tells whether the graph stays at an endpoint instead of being held here: the few places that answer
    differently for the two ask the source, and do not look for the endpoint themselves.
    """

    live: bool

    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer: ...


_NO_ROWS = Page(rows=[], total=None, has_more=False, offset=0)


def bounded(source: GraphSource, seconds: float) -> GraphSource:
    """*source* for a question that must not wait longer than *seconds*: a source that cannot be held to a wait
    of its own (one held in memory honours the timeout it is given) is returned as it is."""
    hold = getattr(source, "bounded", None)
    return hold(seconds) if callable(hold) else source


class LocalSource:
    """A graph held in memory: the whole result is computed, then the window is cut from it."""

    live = False

    def __init__(self, taxonomy: Taxonomy) -> None:
        self._taxonomy = taxonomy

    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer:
        # Imported lazily: sparql_query pulls in rdflib, which is heavy to import.
        from .sparql_query import run_query_on_taxonomy  # noqa: PLC0415

        result = run_query_on_taxonomy(self._taxonomy, query, timeout)
        if result.error:
            return Answer(result, _NO_ROWS)
        if window is None:
            return Answer(result, Page(result.rows, len(result.rows), has_more=False, offset=0))
        return Answer(result, slice_page(result.rows, window))


LIVE_ENDPOINT_ATTRIBUTE = "_ster_live_endpoint"


def live_endpoint_of(taxonomy: Taxonomy) -> Any:
    """The endpoint a session is live on (an ``EndpointSource``), None when its graph is held in memory."""
    return getattr(taxonomy, LIVE_ENDPOINT_ATTRIBUTE, None)


def source_of(taxonomy: Taxonomy) -> GraphSource:
    """The source a session's queries run on: its live endpoint when it has one, else the graph in memory."""
    live = live_endpoint_of(taxonomy)
    if live is None:
        return LocalSource(taxonomy)
    from .live_source import LiveSource  # noqa: PLC0415  # live_source imports this module

    return LiveSource(live)

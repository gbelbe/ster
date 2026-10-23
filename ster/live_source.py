"""A source that asks the SPARQL endpoint for each query instead of holding a copy of its graph.

The window is pushed to the endpoint as a ``LIMIT`` and an ``OFFSET`` (one row more than asked, to know whether
there is more), so a page costs a page, not the graph. No total is claimed: counting would be a second query.
Only ``SELECT`` and ``ASK`` are forwarded; a query that builds a graph has no meaning here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import live_breaker
from . import sparql_endpoint as endpoint
from .graph_source import LIVE_ENDPOINT_ATTRIBUTE, Answer
from .query_shaping import Page, Window, query_form, slice_page, trim_page, windowed

if TYPE_CHECKING:
    from .model import Taxonomy
    from .sparql_endpoint import EndpointSource

LIVE_ROW_CAP = 10_000  # rows read when the caller set no window: a safety net, not a page size
LIVE_TIMEOUT_S = (
    60.0  # the source's own wait; the caller's default (10 s for an agent) is for a local graph
)
_FORWARDED = ("SELECT", "ASK")
_NO_ROWS = Page(rows=[], total=None, has_more=False, offset=0)


def attach_live_endpoint(taxonomy: Taxonomy, source: EndpointSource) -> None:
    """Mark *taxonomy*'s session as live: its queries go to *source*."""
    setattr(taxonomy, LIVE_ENDPOINT_ATTRIBUTE, source)


def ask(source: EndpointSource, text: str, timeout: float) -> endpoint.RemoteAnswer:
    """``endpoint.query`` through the endpoint's overload breaker: refused while it is being left alone.

    Only a timeout of the full wait counts against the endpoint; a shorter wait (a discovery question's own)
    says little about whether it copes, and neither does an error.
    """
    breaker = live_breaker.breaker_for(source)
    breaker.admit()
    try:
        answer = endpoint.query(source, text, timeout)
    except endpoint.EndpointTimeout:
        if timeout >= LIVE_TIMEOUT_S:
            breaker.timed_out()
        else:
            breaker.inconclusive()
        raise
    except endpoint.EndpointError:
        breaker.inconclusive()
        raise
    breaker.answered()
    return answer


def _failed(message: str, *, timed_out: bool = False, overloaded: bool = False) -> Answer:
    from .sparql_query import QueryResult  # noqa: PLC0415  # heavy import, kept lazy

    result = QueryResult([], [], error=message, timed_out=timed_out, overloaded=overloaded)
    return Answer(result, _NO_ROWS)


class LiveSource:
    """Queries run on the endpoint itself, each waiting up to :data:`LIVE_TIMEOUT_S` whatever the caller's *timeout*."""

    def __init__(self, source: EndpointSource, wait: float | None = None) -> None:
        self._source = source
        self._wait = LIVE_TIMEOUT_S if wait is None else wait

    def bounded(self, seconds: float) -> LiveSource:
        """The same source, for a question that must not wait longer than *seconds* (never longer than its own)."""
        return LiveSource(self._source, min(seconds, self._wait))

    def __repr__(self) -> str:
        return f"LiveSource({self._source.shown})"

    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer:
        form = query_form(query)
        if form not in _FORWARDED:
            return _failed("A live endpoint answers SELECT and ASK queries only.")
        window = window or Window(LIVE_ROW_CAP, 0)  # pragma: no mutate
        asked = windowed(query, window)  # None: the end of the query can't be told
        try:
            remote = ask(self._source, query if asked is None else asked, self._wait)
        except live_breaker.EndpointOverloaded as exc:
            return _failed(str(exc), overloaded=True)
        except endpoint.EndpointTimeout as exc:
            return _failed(str(exc), timed_out=True)
        except endpoint.EndpointError as exc:  # includes NotRdfError
            return _failed(str(exc))
        return _answer(form, remote, window, windowed_remotely=asked is not None)


def _answer(
    form: str, remote: endpoint.RemoteAnswer, window: Window, *, windowed_remotely: bool
) -> Answer:
    from .sparql_query import QueryResult  # noqa: PLC0415

    if form == "ASK":
        rows = [["true" if remote.boolean else "false"]]
        return Answer(QueryResult(["result"], rows, query_type="ASK"), Page(rows, None, False, 0))
    result = QueryResult(remote.columns, remote.rows)
    if windowed_remotely:
        return Answer(result, trim_page(remote.rows, window))
    page = slice_page(remote.rows, window)
    return Answer(result, Page(page.rows, None, page.has_more, page.offset))

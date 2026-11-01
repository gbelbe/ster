"""Links to ster's own views for a SPARQL result, and why one may not exist.

Shared by the TUI's query screen and by the MCP ``run_sparql`` tool, so the port,
the URL shape and the eligibility rules live in one place. A caller that builds
these itself works until the configured port changes.

Deliberately returns a **URL and a reason**, and never opens anything. The API
process may be headless, on another machine, or started days ago in a terminal
nobody is watching, so whether a window can be opened is for the caller to
decide: the TUI opens one because it *is* the foreground session, and the MCP
``open_view`` tool does only for an agent on the same machine.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from .view_names import GRAPH, MAP, TIMELINE

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .model import Taxonomy
    from .sparql_query import QueryResult


@dataclass(frozen=True)
class DateRange:
    """An optional [*after*, *before*] bound, timeline-only today.

    A plain pair of strings would do the same job; named so ``assess``'s
    signature reads as intent and a future view (a Gantt export, a "recent
    changes" filter) has somewhere to receive the same two bounds without
    inventing its own spelling of them.
    """

    after: str | None = None
    before: str | None = None


_NO_RANGE: Final = DateRange()
_TIMELINE_PAGE: Final = "/views/timeline/"  # where the timeline tool serves its page
_MAP_PAGE: Final = "/views/map/"  # where the map tool serves its page
_GRAPH_PAGE: Final = "/views/graph/"  # where the graph tool serves its page


@dataclass(frozen=True)
class TimelineOptions(DateRange):
    """A :class:`DateRange` that also says how the timeline opens: grouped, and folded.

    *group* is the swimlane dimension and *lane* the dimension of the lanes inside each (see
    :func:`ster.viz_timeline.time_shapes.is_dimension` for the spelling); *fold* is ``all`` or a comma-separated
    list of swimlane keys. They ride in the link, like the dates, so a view an agent builds opens
    the way the agent meant it. Only the timeline reads them.
    """

    group: str | None = None
    lane: str | None = None
    fold: str | None = None


# A SELECT returns columns; the graph view draws triples. Wrapping rows into
# triples would invent a graph the query never asked for, so the link is refused
# with a reason rather than handed over to render an empty canvas.
GRAPHABLE_QUERY_TYPES: Final = frozenset({"CONSTRUCT", "DESCRIBE"})


def _base(base: str | None = None) -> str:
    """*base* when a request named the server's address, else the saved config.

    A request that arrived over HTTP knows the address its caller used — which
    is right under ``ster serve --port`` too, where the saved config is not.
    """
    if base:
        return base.rstrip("/")
    from .api_server import load_server_config  # noqa: PLC0415

    url, port = load_server_config()
    return f"{url}:{port}"


def map_url(
    sparql: str, focus: str | None = None, base: str | None = None, embed: bool = False
) -> str:
    """Address of the running server's map page, carrying *sparql* to run there.

    Same origin as the API, so the page's own re-runs post to ``/mcp`` without
    CORS; the token stays out of the URL and is embedded by the page, so it does
    not land in browser history.

    *embed* asks for the page without its own header, query box and details panel,
    for showing it inside another page.
    """
    from urllib.parse import quote  # noqa: PLC0415

    page = f"{_base(base)}{_MAP_PAGE}?q={quote(sparql)}"
    page += f"&focus={quote(focus)}" if focus else ""
    return page + ("&embed=1" if embed else "")


def graph_url(sparql: str, base: str | None = None) -> str:
    """Address of the running server's graph page, drawing *sparql*'s triples."""
    from urllib.parse import quote  # noqa: PLC0415

    return f"{_base(base)}{_GRAPH_PAGE}?q={quote(sparql)}"


def timeline_url(
    sparql: str,
    base: str | None = None,
    date_range: DateRange = _NO_RANGE,
    embed: bool = False,
) -> str:
    """Address of the running server's timeline page, dating *sparql*'s rows.

    *date_range* rides in the query string, the same way *sparql* does, so the
    link is the whole request: opening it later, or handing it to someone else,
    reproduces the bounded view rather than the unbounded one a bare ``?q=``
    would reopen.

    *embed* asks for the page without its own header and query box, for showing
    it inside another page.
    """
    from urllib.parse import quote  # noqa: PLC0415

    url = f"{_base(base)}{_TIMELINE_PAGE}?q={quote(sparql)}"
    if date_range.after:
        url += f"&after={quote(date_range.after)}"
    if date_range.before:
        url += f"&before={quote(date_range.before)}"
    for name in ("group", "lane", "fold"):  # only a TimelineOptions has them
        value = getattr(date_range, name, None)
        if value:
            url += f"&{name}={quote(value, safe=':/,')}"
    return url + ("&embed=1" if embed else "")


def is_graphable(result: QueryResult) -> bool:  # noqa: V103  # used by view_payload and the TUI
    """True when *result* is triples the graph view can draw."""
    return bool(result.rows) and result.query_type in GRAPHABLE_QUERY_TYPES


def mappable_count(taxonomy: Taxonomy, result: QueryResult) -> int:
    """How many rows can be placed on a map.

    Counts a row that names an entity carrying geometry as well as one stating
    its own coordinates — detection lives in :mod:`ster.viz_map.geo_results` and knows
    only WGS84, so it works for any ontology rather than one vocabulary.
    """
    from .store import full_graph_rdflib  # noqa: PLC0415
    from .viz_map.geo_results import located_count  # noqa: PLC0415

    return located_count(full_graph_rdflib(taxonomy), result)


def dated_count(taxonomy: Taxonomy, result: QueryResult, date_range: DateRange = _NO_RANGE) -> int:
    """How many moments the timeline would draw for the entities *result* names.

    The same resolution ``POST /api/timeline`` runs for the page, so the count
    is what the reader will see rather than a guess at it — *date_range*
    included, so a bounded query does not get counted as if it were not.
    """
    from .store import full_graph_rdflib  # noqa: PLC0415
    from .viz_shared import is_uri  # noqa: PLC0415
    from .viz_timeline.time_shapes import timeline_items  # noqa: PLC0415

    uris = list(dict.fromkeys(cell for row in result.rows for cell in row if is_uri(str(cell))))
    if not uris:
        return 0
    graph = full_graph_rdflib(taxonomy)
    return len(timeline_items(graph, uris, date_range.after, date_range.before))


def _triple_count(_taxonomy: Taxonomy, result: QueryResult) -> int:
    return len(result.rows) if result.query_type in GRAPHABLE_QUERY_TYPES else 0


def _why_no_graph(result: QueryResult) -> str:
    if result.query_type not in GRAPHABLE_QUERY_TYPES:
        return (
            f"{result.query_type} returns rows, not triples — "
            "use CONSTRUCT or DESCRIBE to draw a graph"
        )
    return f"the {result.query_type} produced no triples — loosen its WHERE clause"


def _why_no_map(_result: QueryResult) -> str:
    return (
        "no row carries coordinates, and no entity named in one does either — "
        "return a place, or a lat/long pair, to map this"
    )


def _why_no_timeline(_result: QueryResult) -> str:
    return (
        "no entity named in the rows carries a date — return things with an "
        "xsd:date, xsd:dateTime or xsd:gYear value to put them on a timeline"
    )


@dataclass(frozen=True)
class _View:
    """What one view needs: how much a result would show in it, why nothing
    would, and the page that draws it.

    Every view's ``count``/``url`` takes a :class:`DateRange`, even the two that
    ignore it — one shape for all three, so a fourth view gains the parameter by
    construction rather than by remembering to add it.
    """

    count: Callable[[Taxonomy, QueryResult, DateRange], int]
    why_empty: Callable[[QueryResult], str]
    url: Callable[[str, str | None, DateRange], str]


# One row per view, so a new view is a row here rather than another branch.
_VIEWS: Final[dict[str, _View]] = {
    GRAPH: _View(
        lambda tax, result, _rng: _triple_count(tax, result),
        _why_no_graph,
        lambda q, base, _rng: graph_url(q, base=base),
    ),
    MAP: _View(
        lambda tax, result, _rng: mappable_count(tax, result),
        _why_no_map,
        lambda q, base, _rng: map_url(q, base=base),
    ),
    TIMELINE: _View(dated_count, _why_no_timeline, timeline_url),
}
VIEWS: Final = tuple(sorted(_VIEWS))


@dataclass(frozen=True)
class ViewLink:
    """A view of a result: its URL and size, or why it cannot be drawn."""

    url: str | None
    reason: str | None
    count: int


@dataclass(frozen=True)
class ViewAsk:
    """Which *view* of a result is wanted, reached on which server *base*, narrowed by which *date_range*."""

    view: str
    base: str | None = None
    date_range: DateRange = _NO_RANGE


def assess(taxonomy: Taxonomy, result: QueryResult, sparql: str, ask: ViewAsk) -> ViewLink:
    """How *result* would look as *view*: a link with a count, or a reason.

    *base* is the server address a request arrived on. A request that arrived
    proves the server is up, so the running check is only for callers with no
    request (the TUI) — asking for the background server alone told every agent
    on ``ster serve``, which starts none, that the server answering it was down.

    The reason is written for whoever asked — it names what is wrong *and* what
    would fix it, because "no" without a next step is the answer that gets
    retried verbatim.
    """
    view, base, date_range = ask.view, ask.base, ask.date_range
    spec = _VIEWS.get(view)
    if spec is None:
        return ViewLink(None, f"unknown view {view!r} — expected one of {', '.join(VIEWS)}", 0)
    if base is None and not _server_running():
        reason = "ster's HTTP server is not running — start it with `ster serve <file>`"
        return ViewLink(None, reason, 0)
    count = spec.count(taxonomy, result, date_range)
    if not count:
        return ViewLink(None, spec.why_empty(result), 0)
    return ViewLink(spec.url(sparql, base, date_range), None, count)


def link_for(  # noqa: V103, PLR0913  # the positional API its callers share; a parameter object is its own change
    taxonomy: Taxonomy,
    result: QueryResult,
    sparql: str,
    view: str,
    base: str | None = None,
    date_range: DateRange = _NO_RANGE,
) -> tuple[str | None, str | None]:
    """``(url, unavailable_reason)`` for opening *result* as *view*; exactly one is set."""
    link = assess(taxonomy, result, sparql, ViewAsk(view, base, date_range))
    return link.url, link.reason


def _server_running() -> bool:
    from .api_server import is_running  # noqa: PLC0415

    return bool(is_running())


def annotate(  # noqa: V103  # called by view_payload
    payload: dict[str, Any],
    taxonomy: Taxonomy,
    result: QueryResult,
    sparql: str,
    ask: ViewAsk | None,
) -> dict[str, Any]:
    """Add ``view_url``/``view_unavailable``/``view_count`` when a view was asked for.

    The rows are returned either way: a view that cannot be built is not a query
    that failed, and an agent that asked for a nicety should not lose the answer
    it actually needed.
    """
    if ask is None:
        return payload
    date_range, ignored = _usable_options(ask.date_range)
    link = assess(taxonomy, result, sparql, ViewAsk(ask.view, ask.base, date_range))
    payload["view_url"] = link.url
    payload["view_unavailable"] = link.reason
    payload["view_count"] = link.count
    if link.url:
        payload["view_hint"] = (
            "Open this URL in a browser. With no browser available, report the URL "
            "as-is — it is reachable for as long as the ster server stays up."
        )
    if ignored:
        payload["view_warning"] = ignored
    if link.url and ask.view == TIMELINE:
        # What the agent may pass as group/lane for *this* result, so it picks from what
        # exists rather than guessing at predicates.
        payload["view_groupings"] = timeline_groupings(taxonomy, result, date_range)
    return payload


def _usable_options(date_range: DateRange) -> tuple[DateRange, str]:
    """*date_range* without a grouping option that is not spelled right, and why one was dropped.

    A bad option does not fail the call: the agent still gets its rows and a working link, plus
    the reason the link is not grouped the way it asked.
    """
    from .viz_timeline.time_shapes import is_dimension  # noqa: PLC0415

    if not isinstance(date_range, TimelineOptions):
        return date_range, ""
    dropped: list[str] = []
    kept = {"group": date_range.group, "lane": date_range.lane}
    for name, value in kept.items():
        if value and not is_dimension(value):
            dropped.append(f"{name}={value!r}")
            kept[name] = None
    if date_range.fold and not all(c.isprintable() and not c.isspace() for c in date_range.fold):
        dropped.append("fold")
        fold = None
    else:
        fold = date_range.fold
    if not dropped:
        return date_range, ""
    options = TimelineOptions(
        date_range.after, date_range.before, kept["group"], kept["lane"], fold
    )
    return options, (
        f"Ignored {', '.join(dropped)}: group and lane are class, none, when:year|quarter|month, "
        "or link:/inverse:/value: followed by a predicate IRI (see view_groupings for this result)."
    )


def timeline_groupings(
    taxonomy: Taxonomy, result: QueryResult, date_range: DateRange = _NO_RANGE
) -> list[dict[str, Any]]:
    """The ways the timeline of *result* could be grouped: ``{by, label, targets}``, best first."""
    from .store import full_graph_rdflib  # noqa: PLC0415
    from .viz_shared import is_uri  # noqa: PLC0415
    from .viz_timeline.time_shapes import groupings, timeline_items  # noqa: PLC0415

    uris = list(dict.fromkeys(cell for row in result.rows for cell in row if is_uri(str(cell))))
    graph = full_graph_rdflib(taxonomy)
    items = timeline_items(graph, uris, date_range.after, date_range.before)
    return [
        {"by": g["by"], "label": g["label"], "targets": g["targets"]}
        for g in groupings(graph, uris, items)
    ]

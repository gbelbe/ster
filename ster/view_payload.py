"""A SPARQL answer that also carries a link to one of ster's views, for the callers that ask for one.

The query side (:mod:`ster.mcp_context`) answers with data and the links of the enabled viz tools. The REST
endpoint is the one caller that still asks, in the same request, for a link to a built-in view: that
step is here, on the viz side of the line, so the query side imports none of the view code.
"""

from __future__ import annotations

from typing import Any, Unpack

from .mcp_context import PayloadOptions, add_links, run_query
from .model import Taxonomy
from .view_links import TimelineOptions, ViewAsk, annotate


class ViewOptions(PayloadOptions, total=False):
    """What shapes the timeline view, on top of how the answer is bounded."""

    after: str | None
    before: str | None
    group: str | None
    lane: str | None
    fold: str | None


def payload_with_view(
    taxonomy: Taxonomy,
    query: str,
    view: str | None,
    base: str | None = None,
    **options: Unpack[ViewOptions],
) -> dict[str, Any]:
    """The answer to *query* and, when *view* is given, ``view_url``/``view_count``/``view_unavailable``.

    The rows come back whether or not the view can be built: a view that cannot is reported as a reason,
    not raised. *after*/*before* only narrow the ``timeline`` view; *group*/*lane*/*fold* say how it opens.
    """
    payload, result = run_query(taxonomy, query, options)
    if result is None:
        return payload
    dates = TimelineOptions(
        options.get("after"),
        options.get("before"),
        options.get("group"),
        options.get("lane"),
        options.get("fold"),
    )
    return add_links(
        annotate(payload, taxonomy, result, query, ViewAsk(view, base, dates) if view else None),
        result,
        query,
        base,
        options,
    )

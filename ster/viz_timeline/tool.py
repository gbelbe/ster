"""The timeline viz tool: a link for results with dates or entities, the page that draws them, and its data route."""

from __future__ import annotations

import html
from collections.abc import Mapping
from typing import Any, Final
from urllib.parse import urlencode

from ..result_profile import ResultProfile
from ..viz_tool import (
    ApiRequest,
    DataAccess,
    PageHost,
    PageRequest,
    Sample,
    ToolSamples,
    ViewDescriptor,
    ViewOffer,
    ViewRefused,
    ViewRequest,
)
from .focus import focused_timeline_query
from .lanes import lanes_of, swimlanes_of
from .named_rows import dated_named
from .time_shapes import groupings, span_of, timeline_items
from .timeline_html import DEFAULT_TIMELINE_QUERY, render_timeline_html
from .validation import validated_dimension, validated_fold, validated_timeline_bound

NAME: Final = "timeline"
ITEMS: Final = "/items"
AFTER: Final = "after"
BEFORE: Final = "before"
GROUP: Final = "group"
LANE: Final = "lane"
FOLD: Final = "fold"
_PAGE_OPTIONS: Final = (AFTER, BEFORE, GROUP, LANE, FOLD)
_FIELD_LIMIT: Final = 2000
_UNPROCESSABLE: Final = 422
_NO_DATES = (
    "no dates to put on a timeline: this result has no date column and no entity to look up; "
    "query entities that carry a date, or add a date column"
)
_OPTION_HELP: Final = {
    AFTER: "Keep only moments on or after this date (a year, a month, a day or a date-time).",
    BEFORE: "Keep only moments on or before this date.",
    GROUP: "Swimlanes: class, link:<iri>, inverse:<iri>, value:<iri> or when:year|quarter|month.",
    LANE: "The lanes inside each swimlane (same spellings; none for a single row).",
    FOLD: "Which swimlanes start folded: all, or their keys separated by commas.",
}


class TimelineTool:
    """Puts the dated entities of a result on a time axis, grouped into swimlanes on request."""

    descriptor = ViewDescriptor(  # noqa: V107  # the registry reads it
        name=NAME,
        kind="timeline",
        label="Timeline",
        description="Draws a result as a timeline of the moments its entities carry, or of its date columns.",
        parameters={
            "type": "object",
            "properties": {
                option: {"type": "string", "description": _OPTION_HELP[option]}
                for option in _PAGE_OPTIONS
            },
        },
    )

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        """A link when the result has a date column or entities to look dates up for, else what would fix it.

        Whether those entities are dated is a question for the graph, which an offer does not ask: the page
        says so when none is.
        """
        if not (profile.dates or profile.iri_columns):
            return ViewOffer.refusal(_NO_DATES)
        asked = {key: request.options[key] for key in _PAGE_OPTIONS if request.options.get(key)}
        query = urlencode({"q": request.sparql, **asked})
        return ViewOffer.link(
            f"{request.base_url.rstrip('/')}/views/{NAME}/?{query}", profile.row_count
        )

    def mount(self, host: PageHost) -> None:  # noqa: V105  # the page host calls it
        host.page("/", self._page)
        host.api(ITEMS, self._items)

    @staticmethod
    def _page(request: PageRequest) -> str:
        """The page, primed with the query it was given or the one a focus entity reaches."""
        asked = request.query
        query = asked.get("q", "")
        focus = asked.get("focus", "")
        if not query and focus and request.data is not None:
            query = focused_timeline_query(request.data.graph(), focus)
        # The validators restrict these to date characters; they are escaped again at this HTML boundary so a
        # future, looser validator cannot reopen a reflected script injection.
        after = html.escape(validated_timeline_bound(asked.get(AFTER, ""), "after") or "") or None
        before = (
            html.escape(validated_timeline_bound(asked.get(BEFORE, ""), "before") or "") or None
        )
        return render_timeline_html(
            query or DEFAULT_TIMELINE_QUERY,
            after=after,
            before=before,
            embed=request.embed,
            group=validated_dimension(asked.get(GROUP, ""), "group"),
            lane=validated_dimension(asked.get(LANE, ""), "lane"),
            fold=validated_fold(asked.get(FOLD, "")),
            items_url=f"/views/{NAME}/api{ITEMS}",
        )

    @staticmethod
    def _items(request: ApiRequest, data: DataAccess) -> Mapping[str, Any]:
        """The moments of the entities in the body, with their lanes, swimlanes, groupings and span."""
        body = request.body
        uris, labels = _strings(body, "uris"), _strings(body, "labels")
        after, before = _text(body, AFTER), _text(body, BEFORE)
        group_by = validated_dimension(_text(body, "group_by"), "group_by", _UNPROCESSABLE)
        lane_by = validated_dimension(_text(body, "lane_by") or "class", "lane_by", _UNPROCESSABLE)
        graph = data.graph()
        items = timeline_items(graph, uris, after, before, group_by, lane_by or "class")
        return {
            "items": items,
            "lanes": lanes_of(items),
            "swimlanes": swimlanes_of(items),
            # What the entities could be grouped by, so the page offers only groupings that exist.
            "groupings": groupings(graph, uris, items),
            "span": span_of(items),
            # Entities that rows name by label alone and that carry a date: the page offers a timeline for them.
            "named": dated_named(graph, labels, after, before),
        }

    def samples(self) -> ToolSamples:  # noqa: V105  # called by the conformance suite
        dated = Sample("a date column", ("month", "n"), (("2024-01", "5"), ("2024-02", "7")))
        entities = Sample(
            "entities", ("s",), (("https://example.org/a",), ("https://example.org/b",))
        )
        names = Sample("names only", ("store",), (("A",), ("B",)))
        hostile = Sample("markup in cells", ("k", "n"), (('<script>alert("x")</script>', "1"),))
        return ToolSamples(shows=(dated, entities), does_not_show=(names,), hostile=(hostile,))


def _strings(body: Mapping[str, Any], key: str) -> list[str]:
    value = body.get(key, [])
    if not (isinstance(value, list) and all(isinstance(each, str) for each in value)):
        raise ViewRefused(f"{key} must be a list of strings", _UNPROCESSABLE)
    return value


def _text(body: Mapping[str, Any], key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > _FIELD_LIMIT:
        raise ViewRefused(
            f"{key} must be text of at most {_FIELD_LIMIT} characters", _UNPROCESSABLE
        )
    return value

"""The map viz tool: a link for results with coordinates or entities, the page that draws them, and its data route."""

from __future__ import annotations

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
from .focus import focused_map_query
from .geo_map_html import DEFAULT_MAP_QUERY, render_map_html
from .geo_shapes import facet_catalogue, map_layers
from .named_rows import placed_named
from .places import place_record, places_wanted

NAME: Final = "map"
LOCATE: Final = "/locate"
SHOW: Final = "show"
FOCUS: Final = "focus"
SHOW_ALL: Final = "all"
_UNPROCESSABLE: Final = 422
_NO_PLACES = (
    "no places to put on a map: this result has no latitude and longitude columns and no entity to look up; "
    "query entities that carry a location, or add coordinate columns"
)
_OPTION_HELP: Final = {
    SHOW: "all draws every result beneath the focus at once; anything else draws one tier of the hierarchy.",
    FOCUS: "An entity IRI: with no query, the map shows what that entity reaches.",
}


class MapTool:
    """Puts the located entities of a result on a map, one tier of the place hierarchy at a time."""

    descriptor = ViewDescriptor(  # noqa: V107  # the registry reads it
        name=NAME,
        kind="map",
        label="Map",
        description="Draws a result as a map of the places its entities carry, or of its latitude and longitude columns.",
        parameters={
            "type": "object",
            "properties": {
                option: {"type": "string", "description": text}
                for option, text in _OPTION_HELP.items()
            },
        },
    )

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        """A link when the result has coordinate columns or entities to look places up for, else what would fix it.

        Whether those entities have geometry is a question for the graph, which an offer does not ask: the page
        says so when none does.
        """
        if not (profile.has_coordinates or profile.iri_columns):
            return ViewOffer.refusal(_NO_PLACES)
        asked = {key: request.options[key] for key in _OPTION_HELP if request.options.get(key)}
        query = urlencode({"q": request.sparql, **asked})
        return ViewOffer.link(
            f"{request.base_url.rstrip('/')}/views/{NAME}/?{query}", profile.row_count
        )

    def mount(self, host: PageHost) -> None:  # noqa: V105  # the page host calls it
        host.page("/", self._page)
        host.api(LOCATE, self._locate)

    @staticmethod
    def _page(request: PageRequest) -> str:
        """The page, primed with the query it was given or the one a focus entity reaches."""
        asked = request.query
        query = asked.get("q", "")
        focus = asked.get(FOCUS, "")
        if not query and focus and request.data is not None:
            query = focused_map_query(request.data.graph(), focus)
        return render_map_html(
            query or DEFAULT_MAP_QUERY,
            show_all=asked.get(SHOW) == SHOW_ALL,
            embed=request.embed,
            locate_url=f"/views/{NAME}/api{LOCATE}",
        )

    @staticmethod
    def _locate(request: ApiRequest, data: DataAccess) -> Mapping[str, Any]:
        """Points and shapes for the entities in the body, skipping any that carry no geography.

        Resolved here rather than in the page's JavaScript so there is one implementation of the geometry ladder and
        of WKT parsing. Layers and the facet catalogue travel with the places, so neither menu needs a second request.
        """
        uris, labels = _strings(request.body, "uris"), _strings(request.body, "labels")
        graph = data.graph()
        records = (
            place_record(graph, uri, is_result) for uri, is_result in places_wanted(graph, uris)
        )
        placed = [record for record in records if record is not None]
        return {
            "places": placed,
            "layers": map_layers(graph),
            "facets": facet_catalogue(graph, [place["uri"] for place in placed]),
            # Entities that rows name by label alone and that could be drawn: the page offers a map for them.
            "named": placed_named(graph, labels),
        }

    def samples(self) -> ToolSamples:  # noqa: V105  # called by the conformance suite
        coordinates = Sample("coordinates", ("lat", "long"), (("48.1", "-1.7"), ("47.2", "-1.5")))
        entities = Sample(
            "entities", ("s",), (("https://example.org/a",), ("https://example.org/b",))
        )
        names = Sample("names only", ("store",), (("A",), ("B",)))
        hostile = Sample("markup in cells", ("k", "n"), (('<script>alert("x")</script>', "1"),))
        return ToolSamples(
            shows=(coordinates, entities), does_not_show=(names,), hostile=(hostile,)
        )


def _strings(body: Mapping[str, Any], key: str) -> list[str]:
    value = body.get(key, [])
    if not (isinstance(value, list) and all(isinstance(each, str) for each in value)):
        raise ViewRefused(f"{key} must be a list of strings", _UNPROCESSABLE)
    return value

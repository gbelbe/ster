"""ster's own :class:`~ster.core.ports.ViewCatalog`: the map, the timeline and the graph, over the modules that draw them.

Installed by the composition root (the CLI), never imported by a front-end. Each module is loaded when its view is
first asked about, so a catalog costs nothing until it is used.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import rdflib

from .core.ports import ViewerServer

MAP = "map"
TIMELINE = "timeline"
GRAPH = "graph"
_VIEWS = [GRAPH, MAP, TIMELINE]


class ApiViews:
    """The views of the local server; it asks *viewer* where that server listens."""

    def __init__(self, viewer: ViewerServer) -> None:
        self._viewer = viewer

    def names(self) -> list[str]:
        return list(_VIEWS)

    def count(self, view: str, graph: Any, result: Any) -> int:
        if view == MAP:
            from .viz_map.geo_results import located_count  # noqa: PLC0415

            return located_count(graph, result)
        if view == TIMELINE:
            from .viz_timeline.time_results import dated_count  # noqa: PLC0415

            return dated_count(graph, result)
        if view == GRAPH:
            from .view_links import is_graphable  # noqa: PLC0415

            return len(result.rows) if is_graphable(result) else 0
        return 0

    def has_any(self, view: str, graph: Any) -> bool:
        if view == MAP:
            from .viz_map.geo_shapes import anything_located  # noqa: PLC0415

            return anything_located(graph)
        if view == TIMELINE:
            from .viz_timeline.time_shapes import anything_dated  # noqa: PLC0415

            return anything_dated(graph)
        return False

    def reaches(self, view: str, graph: Any, uri: str) -> bool:
        node = rdflib.URIRef(uri)
        if view == MAP:
            from .viz_map.geo_shapes import located_from  # noqa: PLC0415

            return bool(located_from(graph, node))
        if view == TIMELINE:
            from .viz_timeline.time_shapes import dated_from  # noqa: PLC0415

            return bool(dated_from(graph, node))
        return False

    def url(self, view: str, sparql: str, focus: str | None = None) -> str:
        if view == MAP:
            from .view_links import map_url  # noqa: PLC0415

            return map_url(sparql, focus)
        if view == TIMELINE:
            host, port = self._viewer.address()
            page = f"{host}:{port}/views/timeline/?q={quote(sparql)}"
            return page + (f"&focus={quote(focus)}" if focus else "")
        if view == GRAPH:
            from .view_links import graph_url  # noqa: PLC0415

            return graph_url(sparql)
        return ""

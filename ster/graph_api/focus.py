"""The queries a page is primed with when it is opened on one entity."""

from __future__ import annotations

import rdflib

from ..viz_shared import labelled_things_query


def focused_map_query(graph: rdflib.Graph, focus: str) -> str:
    """A map query over exactly what *focus* can put on a map, or "" for nothing.

    Built here rather than passed through the URL: a brand reaches every one of
    its stores, and 145 IRIs in a query string is a link nobody can send. The
    page carries it instead, where it also shows under "Show query" — so the
    reader can see what was asked and edit it, rather than facing a map that
    filtered itself for reasons it will not explain.
    """
    from ..viz_map.geo_shapes import located_from  # noqa: PLC0415

    reachable = located_from(graph, rdflib.URIRef(focus))
    return labelled_things_query(reachable)

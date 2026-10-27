"""Places for the map: the graph the session makes, the places a request wants, one place as a record."""

from __future__ import annotations

from typing import Any

import rdflib

from ..model import Taxonomy


def graph_for_locate(taxonomy: Taxonomy) -> Any:
    """The whole session as one graph, for geometry lookups.

    This used to re-parse the source files, because a rebuilt model dropped
    wgs:lat/long and every GeoSPARQL triple and a map fed from it found nothing
    to place. Residue and literal_values fixed that: the model now carries the
    arbitrary predicates it once lost, and ``full_graph_rdflib`` reproduces 22,543 of
    the retail ontology's 22,546 triples — the three it does not are a second
    file's ``owl:Ontology`` header, which no map draws.

    Reading the model rather than the disk means the map shows the session the
    user is in, not the last thing written, and it sees the statements a context
    file makes about entities the editable file defines. Those are merged into
    the model and are not recoverable by parsing either file alone.
    """
    from ..store import full_graph_rdflib  # noqa: PLC0415

    return full_graph_rdflib(taxonomy)


def places_wanted(graph: rdflib.Graph, uris: list[str]) -> list[tuple[str, bool]]:
    """The requested URIs, plus every place containing one, flagged as context.

    The result decides the hierarchy. Rows come back as results; the places
    containing them come back as context, so a query for stores groups under
    exactly the cities and countries that hold one — and a city with no store
    never appears. A query for cities gets every city for the same reason.
    """
    from ..viz_map.geo_shapes import place_ancestors  # noqa: PLC0415

    wanted: list[tuple[str, bool]] = [(uri, True) for uri in uris]
    seen = set(uris)
    for uri in uris:
        for ancestor in place_ancestors(graph, rdflib.URIRef(uri)):
            if ancestor not in seen:
                seen.add(ancestor)
                wanted.append((ancestor, False))
    return wanted


def place_record(graph: rdflib.Graph, uri: str, is_result: bool) -> dict[str, Any] | None:
    """One place as the map wants it, positioned or not.

    A place with no geometry is kept rather than dropped. An ontology may hold
    entities it deliberately will not plot — a store outside the mapped area, a
    grouping tier with no shape of its own — and dropping them took them out of
    the *totals* as well as the map, so a country's count silently excluded the
    ones it could not draw. That makes the figure wrong rather than partial.

    None is returned only for a URI that is not in the graph at all.
    """
    from ..viz_map.geo_results import label_of  # noqa: PLC0415
    from ..viz_map.geo_shapes import (  # noqa: PLC0415
        badges_of,
        facets_of,
        geometry_of,
        image_of,
        numeric_literals,
        place_ancestors,
        place_level,
        place_parent,
        place_type,
    )

    node = rdflib.URIRef(uri)
    if (node, None, None) not in graph:
        return None
    geometry = geometry_of(graph, node)
    latitude, longitude = geometry.centroid if geometry else (None, None)
    return {
        "uri": uri,
        # False when the place is real but has nowhere to be drawn. The client
        # counts it and skips it when plotting.
        "mapped": geometry is not None,
        "label": label_of(graph, node),
        "lat": latitude,
        "long": longitude,
        # A bare point is already carried by lat/long.
        "shape": None if (geometry is None or geometry.kind == "Point") else geometry.geojson,
        # Depth in the class hierarchy, and the containing place: together these
        # let the map draw one level at a time and descend, without knowing what
        # the levels are called.
        "level": place_level(graph, node),
        "parent": place_parent(graph, node),
        "kind": place_type(graph, node),
        "ancestors": place_ancestors(graph, node),
        # False for a place pulled in only to group the results.
        "result": is_result,
        # Numeric properties, so the panel can total a branch.
        "figures": numeric_literals(graph, node),
        # What this place *is*, as opposed to where: the filter menu reads these,
        # and which exist is a property of the ontology rather than of ster.
        "facets": facets_of(graph, node),
        # Who operates here: entities pointing at this place that carry a logo.
        # Drawn on the shape, so only a place with geometry can use them.
        "badges": badges_of(graph, uri) if geometry is not None else [],
        # A picture of this place itself. When the ontology gives one, the map
        # draws it instead of a dot — what a thing looks like is the ontology's
        # to say, not ster's.
        "icon": image_of(graph, node),
    }

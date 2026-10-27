"""Result rows that name entities without pointing at them: a label where an IRI would have been.

An agent often answers with a store's name and its city's name and no IRI, and a name cannot be placed or dated by
itself. These helpers look the names up as labels in the graph, so a page can tell a person "these rows name N places"
and offer the map or the timeline, rather than say nothing. Counting only: what is drawn still comes from the IRIs.
"""

from __future__ import annotations

import rdflib

from ..viz_shared import entities_named


def placed_named(graph: rdflib.Graph, labels: list[str]) -> int:
    """How many entities named by *labels* have somewhere to be drawn."""
    from .geo_shapes import geometry_of  # noqa: PLC0415

    return sum(
        1
        for uri in entities_named(graph, labels)
        if geometry_of(graph, rdflib.URIRef(uri)) is not None
    )

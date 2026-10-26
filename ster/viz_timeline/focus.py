"""The query the timeline page is primed with when it is opened on one entity."""

from __future__ import annotations

import rdflib

from ..viz_shared import labelled_things_query
from .time_shapes import dated_from


def focused_timeline_query(graph: rdflib.Graph, focus: str) -> str:
    """A timeline query over exactly what *focus* can put on an axis, or "".

    The mirror of :func:`ster.graph_api.focus.focused_map_query`, and built server-side for the same
    reason: a procedure reaches its events, its deadlines and its provenance, and
    those IRIs belong in the page rather than in a link nobody can send.
    """
    reachable = dated_from(graph, rdflib.URIRef(focus))
    return labelled_things_query(reachable)

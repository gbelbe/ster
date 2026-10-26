"""The queries a page is primed with when it is opened on one entity."""

from __future__ import annotations

from typing import Any

import rdflib


def _labelled_things_query(things: Any) -> str:
    """SELECT each of *things* with its label, or "" when there is none to ask about.

    Shared by the focused map and timeline queries: they differ only in which
    IRIs *focus* reaches, never in how those IRIs are asked for.
    """
    if not things:
        return ""
    values = " ".join(f"<{uri}>" for uri in things)
    return (
        "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n\n"
        "SELECT DISTINCT ?thing ?name\n"
        "WHERE {\n"
        f"  VALUES ?thing {{ {values} }}\n"
        "  OPTIONAL { ?thing rdfs:label ?name }\n"
        "}"
    )


def focused_map_query(graph: rdflib.Graph, focus: str) -> str:
    """A map query over exactly what *focus* can put on a map, or "" for nothing.

    Built here rather than passed through the URL: a brand reaches every one of
    its stores, and 145 IRIs in a query string is a link nobody can send. The
    page carries it instead, where it also shows under "Show query" — so the
    reader can see what was asked and edit it, rather than facing a map that
    filtered itself for reasons it will not explain.
    """
    from ..geo_shapes import located_from  # noqa: PLC0415

    reachable = located_from(graph, rdflib.URIRef(focus))
    return _labelled_things_query(reachable)


def focused_timeline_query(graph: rdflib.Graph, focus: str) -> str:
    """A timeline query over exactly what *focus* can put on an axis, or "".

    The mirror of :func:`focused_map_query`, and built server-side for the same
    reason: a procedure reaches its events, its deadlines and its provenance, and
    those IRIs belong in the page rather than in a link nobody can send.
    """
    from ..viz_timeline.time_shapes import dated_from  # noqa: PLC0415

    reachable = dated_from(graph, rdflib.URIRef(focus))
    return _labelled_things_query(reachable)

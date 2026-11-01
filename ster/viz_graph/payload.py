"""The nodes and edges of a CONSTRUCT or DESCRIBE answer, in the shape the graph page draws.

Triples already are nodes and edges: nothing has to agree in advance on which column means "source". A node
the query gave no name is named from the session's graph, which knows the labels and types of what it holds.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Any, Final

from rdflib import RDF, RDFS, Graph, URIRef
from rdflib.namespace import OWL, SKOS

LABEL: Final = "label"
NODES: Final = "nodes"
EDGES: Final = "edges"
LAYOUT: Final = "layout"
KIND: Final = "kind"
_TRIPLE: Final = 3  # subject, predicate, object
_SUBCLASS: Final = "subClassOf"
_LAYOUT: Final = "cose"

# Predicates that describe a node rather than link two, so they become labels and types, not edges.
_LABEL_PREDICATES = frozenset({str(RDFS.label), str(SKOS.prefLabel)})
_CLASS_TYPES = frozenset({str(OWL.Class), str(RDFS.Class)})
_UNINFORMATIVE_TYPES = frozenset({str(OWL.NamedIndividual), str(OWL.Thing)})
_URI_SCHEMES = ("http://", "https://", "urn:")  # NOSONAR - scheme test, not a connection

# Above this many nodes the lookup of names is skipped: the page would draw dots anyway.
NAME_AT_MOST: Final = 2000


def plain(literal: str) -> str:
    """A literal as the reader sees it: no surrounding quotes, no language tag."""
    text = literal.strip()
    if text.startswith('"'):
        closing = text.rfind('"')
        if closing > 0:
            return text[1:closing]
    return text


def local_name(uri: str) -> str:
    """The readable tail of a URI, for a node with no label of its own."""
    return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1] or uri


def split_triple(line: str) -> tuple[str, str, str] | None:
    """One stringified triple back into (subject, predicate, object); None when it cannot be drawn.

    Only URI subjects and predicates make a graph: a blank node has nothing to draw, and a malformed line is
    skipped rather than guessed at.
    """
    parts = line.split(None, _TRIPLE - 1)
    if len(parts) != _TRIPLE:
        return None
    subject, predicate, obj = (p.strip() for p in parts)
    obj = obj.rstrip(" .").strip()
    if any(token.startswith("_:") for token in (subject, predicate, obj)):
        return None
    return (subject.strip("<>"), predicate.strip("<>"), obj.strip("<>"))


def graph_from_triples(triples: Sequence[tuple[str, str, str]]) -> dict[str, Any]:
    """The page's payload for *triples*; a link's target is a node too, even when the query said nothing of it."""
    labels: dict[str, str] = {}
    types: dict[str, set[str]] = {}
    links: list[tuple[str, str, str]] = []
    subjects: set[str] = set()
    for subject, predicate, obj in triples:
        subjects.add(subject)
        if predicate in _LABEL_PREDICATES:
            labels.setdefault(subject, plain(obj))
        elif predicate == str(RDF.type):
            types.setdefault(subject, set()).add(obj)
        elif predicate == str(RDFS.subClassOf):
            links.append((subject, obj, _SUBCLASS))
        elif obj.startswith(_URI_SCHEMES):
            links.append((subject, obj, local_name(predicate)))
    for source, target, _kind in links:
        subjects.update((source, target))
    nodes = [
        {
            "id": uri,
            LABEL: labels.get(uri, local_name(uri)),
            "type": "class" if types.get(uri, set()) & _CLASS_TYPES else "individual",
        }
        for uri in sorted(subjects)
    ]
    ids = itertools.count()
    # The edge says which relation it is; subClassOf keeps its silent styling.
    edges = [
        {
            "id": f"q{next(ids)}",
            "source": s,
            "target": t,
            "type": kind,
            LABEL: "" if kind == _SUBCLASS else kind,
        }
        for s, t, kind in links
    ]
    return {NODES: nodes, EDGES: edges, LAYOUT: _LAYOUT}


def no_graph(message: str, code: str) -> dict[str, Any]:
    """The payload of a query that drew nothing: empty, with the reason and its code, so the page can say why."""
    return {NODES: [], EDGES: [], LAYOUT: _LAYOUT, "error": message, "code": code}


def name_from(graph: Graph, payload: dict[str, Any]) -> None:
    """Give an unnamed node the label the session's graph knows, and say what kind of thing each individual is."""
    individuals = [n for n in payload[NODES] if n["type"] == "individual"]
    if len(payload[NODES]) > NAME_AT_MOST:
        return
    for node in payload[NODES]:
        if node[LABEL] == local_name(node["id"]):
            node[LABEL] = _label_in(graph, URIRef(node["id"])) or node[LABEL]
    for node in individuals:
        kind = _kind_in(graph, URIRef(node["id"]))
        if kind:
            node[KIND] = kind


def _label_in(graph: Graph, subject: URIRef) -> str:
    for predicate in (SKOS.prefLabel, RDFS.label):
        values = sorted(str(v) for v in graph.objects(subject, predicate))
        if values:
            return values[0]
    return ""


def _kind_in(graph: Graph, subject: URIRef) -> str:
    kinds = sorted(
        str(t)
        for t in graph.objects(subject, RDF.type)
        if isinstance(t, URIRef) and str(t) not in _UNINFORMATIVE_TYPES
    )
    if not kinds:
        return ""
    return _label_in(graph, URIRef(kinds[0])) or local_name(kinds[0])


def graph_from_rows(rows: Sequence[Sequence[str]], graph: Graph) -> dict[str, Any]:
    """The payload for the triples in *rows* (one stringified triple a row), named from *graph* where it can."""
    triples = [t for t in (split_triple(row[0]) for row in rows if row and row[0]) if t]
    payload = graph_from_triples(triples)
    name_from(graph, payload)
    return payload

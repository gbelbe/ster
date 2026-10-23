"""One entity at an endpoint: its own triples first, the declared names as a fallback, the cause when neither.

An entity is asked for by its exact address, the narrowest question there is. What comes back is shaped like the
sheet of an entity held in a file (kind, label, labels, descriptions, parents, types) plus every predicate with
all its values. What the endpoint could not say is told, and an endpoint that could not be asked is never
answered as an unknown address: that would say the entity does not exist.
"""

from __future__ import annotations

from typing import Any, Final

from . import sparql_endpoint as endpoint
from .live_source import ask
from .live_vocabulary import LiveFacts, facts_of, failure, label_terms
from .sparql_endpoint import EndpointSource

PROPERTY_CAP: Final = 100  # triples asked for about one entity
ENTITY_TIMEOUT_S: Final = (
    15.0  # one entity is asked for while an agent waits, not for the minute a query may take
)
_CHILDREN_PART: Final = "the children"
_CHILDREN_REASON: Final = "not asked at an endpoint: finding them is a question about every subject"
_TRIPLES_PART: Final = "the triples of the entity"
_PARENTS: Final = "parents"
_LABELS: Final = "labels"
_DESCRIPTIONS: Final = "descriptions"
_SCHEMA: Final = "schema"
_ENDPOINT: Final = "endpoint"
_TYPES: Final = "types"


def _predicates() -> dict[str, tuple[str, ...]]:
    """The predicates a sheet is made of, from rdflib: its labels, its descriptions, its types, its parents."""
    from rdflib.namespace import OWL, RDF, RDFS, SKOS  # noqa: PLC0415

    return {
        _LABELS: tuple(label_terms()),
        _DESCRIPTIONS: (str(SKOS.definition), str(RDFS.comment)),
        _TYPES: (str(RDF.type),),
        _PARENTS: (str(SKOS.broader), str(RDFS.subClassOf)),
        "class_kinds": (str(OWL.Class), str(RDFS.Class)),
    }


def _kind(types: list[str]) -> str:
    """The kind of entity its types make it, as a file's sheet names kinds."""
    from rdflib.namespace import OWL, RDF, SKOS  # noqa: PLC0415

    by_type = {
        **dict.fromkeys(_predicates()["class_kinds"], "class"),
        str(SKOS.Concept): "concept",
        str(SKOS.ConceptScheme): "scheme",
        **dict.fromkeys(
            (
                str(OWL.ObjectProperty),
                str(OWL.DatatypeProperty),
                str(OWL.AnnotationProperty),
                str(RDF.Property),
            ),
            "property",
        ),
    }
    return next((by_type[each] for each in types if each in by_type), "individual")


def _local_name(uri: str) -> str:
    return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def _declared(facts: LiveFacts, uri: str) -> dict[str, Any] | None:
    """What the declared names tell of *uri*, when it is one of them."""
    for kind, names in (
        ("class", facts.classes),
        ("type", facts.types),
        ("property", facts.predicates),
    ):
        if uri in (names or []):
            return _sheet(uri, kind, {})
    return None


def _values(properties: dict[str, list[str]], names: tuple[str, ...]) -> list[str]:
    return [value for name in names if name in properties for value in properties[name]]


def _sheet(uri: str, kind: str, properties: dict[str, list[str]]) -> dict[str, Any]:
    """The sheet of *uri*, shaped like a file's, from the *properties* the endpoint gave (none: only its name)."""
    from_names = _predicates()
    labels = _values(properties, from_names[_LABELS])
    return {
        "uri": uri,
        "kind": kind,
        "label": labels[0] if labels else _local_name(uri),
        _LABELS: labels,
        _DESCRIPTIONS: _values(properties, from_names[_DESCRIPTIONS]),
        _PARENTS: [
            {"uri": parent, "label": _local_name(parent)}
            for parent in _values(properties, from_names[_PARENTS])
        ],
        "children": None,
        _TYPES: _values(properties, from_names[_TYPES]),
        "properties": properties,
    }


def _properties(source: EndpointSource, uri: str) -> dict[str, list[str]]:
    answer = ask(
        source, f"SELECT ?p ?o WHERE {{ <{uri}> ?p ?o }} LIMIT {PROPERTY_CAP}", ENTITY_TIMEOUT_S
    )
    grouped: dict[str, list[str]] = {}
    for predicate, value, *_ in answer.rows:
        grouped.setdefault(predicate, []).append(value)
    return grouped


def _told(sheet: dict[str, Any], origin: str, not_read: list[dict[str, str]]) -> dict[str, Any]:
    """*sheet* with where it came from and what could not be read for it."""
    return {**sheet, "source": origin, "not_read": not_read}


def entity(source: EndpointSource, uri: str) -> dict[str, Any]:
    """The sheet of *uri*: from its own triples; else, when it has none or they could not be had, from the
    declared names; else unknown, or the endpoint's own failure."""
    try:
        facts = facts_of(source)
    except endpoint.EndpointError as exc:
        return failure(exc)
    missing = [{"part": _CHILDREN_PART, "reason": _CHILDREN_REASON}]
    try:
        properties = _properties(source, uri)
    except endpoint.EndpointError as exc:
        declared = _declared(facts, uri)
        if declared is None:
            return failure(exc)
        return {
            **declared,
            "source": "schema",
            "not_read": [*missing, {"part": _TRIPLES_PART, "reason": str(exc)}],
        }
    if properties:
        sheet = _sheet(uri, _kind(_values(properties, _predicates()[_TYPES])), properties)
        return _told(sheet, _ENDPOINT, missing)
    declared = _declared(facts, uri)
    if declared is None:
        return {"error": "unknown_uri", "uri": uri}
    return _told(declared, _SCHEMA, missing)

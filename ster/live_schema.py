"""The part of an endpoint a live session reads: its schema, asked for term by term, light questions first.

Classes and properties (with their labels, domains, ranges and hierarchy), the ontology header, and for SKOS the
concept schemes and their top concepts. Everything else is reached by the queries an agent writes.

One CONSTRUCT for all of it was lost whole when its slowest term timed out. A store that infers its schema makes
``rdf:Property`` and the like by far the most expensive questions there are (55-65 s against 3-6 s for the rest, on
the GraphDB this was measured on), and heavy questions asked together starve the light ones. So each kind of term
is asked on its own, the light ones first, a few at a time and all of them within one budget of time: what answers
is kept, what does not is named, and a refusal of the credentials still stops everything.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from . import sparql_endpoint as endpoint

if TYPE_CHECKING:
    from .sparql_endpoint import EndpointSource, Progress

SCHEMA_TRIPLES_CAP = 200_000  # per part, a safety net far above the schema of any real ontology
SCHEMA_BUDGET_S: Final = 60.0  # the whole wait for the schema, whatever the number of parts
PART_WORKERS: Final = (
    2  # how many parts are asked at once; more only slows a store that answers one by one
)


@dataclass(frozen=True)
class SchemaPart:
    """One question about the schema: what the reader is told it is called, and the CONSTRUCT that asks it."""

    name: str
    query: str


@dataclass(frozen=True)
class SchemaStatus:
    """Which parts of the schema were read and which were not (with the reason, in the endpoint's words)."""

    read: tuple[str, ...]
    missing: tuple[tuple[str, str], ...] = ()

    @property
    def complete(self) -> bool:
        return not self.missing

    def note(self) -> str | None:
        """The missing parts and why, for the reader; None when nothing is missing."""
        if self.complete:
            return None
        by_reason: dict[str, list[str]] = {}
        for name, reason in self.missing:
            by_reason.setdefault(reason, []).append(name)
        return "; ".join(f"{', '.join(names)}: {reason}" for reason, names in by_reason.items())


@dataclass(frozen=True)
class SchemaRead:
    """The Turtle of the parts that answered, merged, and what was and was not read."""

    data: bytes
    status: SchemaStatus


def _construct(pattern: str) -> str:
    return f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ {pattern} ?s ?p ?o }} LIMIT {SCHEMA_TRIPLES_CAP}"


def schema_parts() -> tuple[SchemaPart, ...]:
    """The questions that, together, ask an endpoint for its schema, the light ones first."""
    # Lazy, like the other users of rdflib: the namespaces come from it, not from literals of ours.
    from rdflib.namespace import OWL, RDF, RDFS, SKOS  # noqa: PLC0415

    def of_kind(name: str, kind: object) -> SchemaPart:
        return SchemaPart(name, _construct(f"?s a <{kind}> ."))

    schemes = (
        f"{{ ?s a <{SKOS.ConceptScheme}> }} "
        f"UNION {{ ?s <{SKOS.topConceptOf}> ?scheme }} "
        f"UNION {{ ?scheme <{SKOS.hasTopConcept}> ?s }}"
    )
    return (
        of_kind("the ontology header", OWL.Ontology),
        SchemaPart("the concept schemes", _construct(schemes)),
        of_kind("the annotation properties", OWL.AnnotationProperty),
        of_kind("the RDFS classes", RDFS.Class),
        of_kind("the OWL classes", OWL.Class),
        of_kind("the object properties", OWL.ObjectProperty),
        of_kind("the datatype properties", OWL.DatatypeProperty),
        of_kind("the other properties", RDF.Property),
    )


def _ask(
    source: EndpointSource, part: SchemaPart, deadline: float
) -> tuple[bytes | None, endpoint.EndpointError | None]:
    """The Turtle of *part*, or the error that kept it from us; a part left with no time is not asked."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return None, endpoint.EndpointTimeout(
            f"{source.shown} was not asked: the {SCHEMA_BUDGET_S:g} s for the schema were spent."
        )
    try:
        return endpoint.fetch(
            replace(source, timeout=max(0.1, round(remaining, 1))), query=part.query
        ), None
    except endpoint.EndpointError as exc:
        return None, exc


def merge_turtle(documents: list[bytes]) -> bytes:
    """One Turtle document for the triples of *documents*, a blank node of one never being one of another."""
    from rdflib import Graph  # noqa: PLC0415

    merged = Graph()
    for document in documents:
        merged += Graph().parse(
            data=document, format="turtle"
        )  # each parse names its blank nodes anew
    return merged.serialize(format="turtle").encode("utf-8")


def read_schema(source: EndpointSource, progress: Progress | None = None) -> SchemaRead:
    """The schema of *source*, part by part; what could not be read is named, a refused login is raised."""
    deadline = time.monotonic() + min(source.timeout, SCHEMA_BUDGET_S)
    parts = schema_parts()
    if progress is not None:
        progress(5, "Contacting the endpoint")
    with ThreadPoolExecutor(max_workers=PART_WORKERS) as pool:
        outcomes = list(pool.map(lambda part: _ask(source, part, deadline), parts))
    for _data, error in outcomes:
        if isinstance(error, endpoint.EndpointAuthError):
            raise error
    answered = [(part, data) for part, (data, _error) in zip(parts, outcomes, strict=True) if data]
    missing = tuple(
        (part.name, str(error))
        for part, (_data, error) in zip(parts, outcomes, strict=True)
        if error is not None
    )
    documents = [data for _part, data in answered]
    status = SchemaStatus(tuple(part.name for part, _data in answered), missing)
    return SchemaRead(merge_turtle(documents) if documents else b"", status)

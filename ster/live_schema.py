"""The part of an endpoint a live session reads: its schema, as one CONSTRUCT.

Classes and properties (with their labels, domains, ranges and hierarchy), the ontology header, and for SKOS the
concept schemes and their top concepts. Everything else is reached by the queries an agent writes.
"""

from __future__ import annotations

from typing import Any

SCHEMA_TRIPLES_CAP = 200_000  # a safety net, far above the schema of any real ontology


def schema_kinds() -> tuple[Any, ...]:
    """The types whose instances belong to a schema: classes, properties, the ontology header, SKOS schemes."""
    # Lazy, like the other users of rdflib: the namespaces come from it, not from literals of ours.
    from rdflib.namespace import OWL, RDF, RDFS, SKOS  # noqa: PLC0415

    return (
        OWL.Ontology,
        OWL.Class,
        RDFS.Class,
        OWL.ObjectProperty,
        OWL.DatatypeProperty,
        OWL.AnnotationProperty,
        RDF.Property,
        SKOS.ConceptScheme,
    )


def schema_query() -> str:
    """The CONSTRUCT that asks an endpoint for its schema."""
    from rdflib.namespace import SKOS  # noqa: PLC0415

    values = " ".join(f"<{kind}>" for kind in schema_kinds())
    return (
        "CONSTRUCT { ?s ?p ?o } WHERE { "
        f"{{ ?s a ?kind . VALUES ?kind {{ {values} }} }} "
        f"UNION {{ ?s <{SKOS.topConceptOf}> ?scheme }} "
        f"UNION {{ ?scheme <{SKOS.hasTopConcept}> ?s }} "
        f"?s ?p ?o }} LIMIT {SCHEMA_TRIPLES_CAP}"
    )

"""IRI findings ster makes from its model, which turtle-lsp cannot make about a Turtle file.

Two: an invalid IRI (below) and an entity named by a ``file:`` IRI.

turtle-lsp reads a space or another illegal character in a Turtle IRI as a syntax error, and reports the statement.
ster loads such a file anyway and must say *which IRI* is bad, so the Problems list can offer to rename it or repoint
the links to it. This reads every IRI the model holds: pure, a :class:`~ster.model.Taxonomy` in, issue dicts out.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..model import Taxonomy

CHECK_ID = "invalid-iri"
FILE_SCHEME_ID = "file-scheme-iri"

# What an IRI may never contain (control characters, every kind of space and the characters below), and a percent sign that is not followed by two hexadecimal digits.
_ILLEGAL = re.compile(
    r'[\x00-\x20<>"{}|\\^`\x7f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]'
)
_BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")


def is_invalid(iri: str) -> bool:
    """Whether *iri* breaks the rules of an IRI: an illegal character, a second ``#``, or a broken ``%`` escape."""
    return bool(_ILLEGAL.search(iri)) or iri.count("#") > 1 or bool(_BAD_PERCENT.search(iri))


def entity_iris(taxonomy: Taxonomy) -> Iterable[str]:
    """The IRI of every entity the model holds."""
    for group in (
        taxonomy.concepts,
        taxonomy.schemes,
        taxonomy.owl_classes,
        taxonomy.owl_properties,
        taxonomy.owl_individuals,
    ):
        for entity in group.values():
            yield entity.uri


def _iris(taxonomy: Taxonomy) -> Iterable[str]:
    """Every IRI the model holds: the entities and what they point at."""
    yield from entity_iris(taxonomy)
    for concept in taxonomy.concepts.values():
        for field in (
            concept.broader,
            concept.narrower,
            concept.related,
            concept.broad_match,
            concept.narrow_match,
            concept.related_match,
            concept.exact_match,
            concept.close_match,
        ):
            yield from field
        if concept.top_concept_of:
            yield concept.top_concept_of
    for scheme in taxonomy.schemes.values():
        yield from scheme.top_concepts
    for cls in taxonomy.owl_classes.values():
        yield from (*cls.sub_class_of, *cls.equivalent_class, *cls.disjoint_with)
    for prop in taxonomy.owl_properties.values():
        yield from (*prop.domains, *prop.ranges, *prop.sub_property_of, *prop.inverse_of)
    for individual in taxonomy.owl_individuals.values():
        yield from individual.types


def issues_of(taxonomy: Taxonomy) -> list[dict[str, str]]:
    """One error per invalid IRI of *taxonomy*, in the order first met, each named by the IRI itself."""
    seen: set[str] = set()
    issues = []
    for iri in _iris(taxonomy):
        if iri in seen or not is_invalid(iri):
            continue
        seen.add(iri)
        issues.append(
            {
                "severity": "error",
                "check_id": CHECK_ID,
                "message": f"Invalid IRI '{iri}'",
                "subject": iri,
            }
        )
    return issues


def file_scheme_issues_of(taxonomy: Taxonomy) -> list[dict[str, str]]:
    """One error per entity named by a ``file:`` IRI: a path rdflib made from a relative IRI, not an address to keep."""
    return [
        {
            "severity": "error",
            "check_id": FILE_SCHEME_ID,
            "message": f"Entity IRI uses the file: scheme: {iri}",
            "subject": iri,
        }
        for iri in dict.fromkeys(entity_iris(taxonomy))
        if iri.startswith("file:")
    ]

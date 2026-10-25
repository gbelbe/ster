"""Classes and individuals of a taxonomy, as the read side shows them."""

from __future__ import annotations

from ..model import Label, LabelType, OWLIndividual, Taxonomy
from .errors import Refused
from .models import (
    ClassOut,
    IndividualIn,
    IndividualOut,
    LabelIn,
    PropertyAssertionOut,
    PropertySummary,
)
from .naming import INDIVIDUAL, namespace, slugify, unique_uri


def individual_out(uri: str, ind: OWLIndividual) -> IndividualOut:
    """The wire shape of one individual."""
    return IndividualOut(
        uri=uri,
        class_uri=ind.types[0] if ind.types else None,
        labels=[LabelIn(lang=lb.lang, value=lb.value) for lb in ind.labels],
        property_values=[
            PropertyAssertionOut(property_uri=pv[0], target_uri=pv[1]) for pv in ind.property_values
        ],
    )


def individuals_out(tax: Taxonomy, type_uri: str | None) -> list[IndividualOut]:
    """Every individual, or only those carrying *type_uri* as an rdf:type."""
    return [
        individual_out(uri, ind)
        for uri, ind in tax.owl_individuals.items()
        if type_uri is None or type_uri in ind.types
    ]


def class_out(tax: Taxonomy, uri: str) -> ClassOut:
    cls = tax.owl_classes[uri]
    children = [u for u, c in tax.owl_classes.items() if uri in c.sub_class_of]
    props: list[PropertySummary] = []
    for prop in tax.owl_properties.values():
        if prop.prop_type != "ObjectProperty":
            continue
        if not prop.domains or any(d == uri or is_ancestor(tax, uri, d) for d in prop.domains):
            range_uri = prop.ranges[0] if prop.ranges else None
            range_label: str | None = None
            if range_uri and range_uri in tax.owl_classes:
                range_label = tax.owl_classes[range_uri].label()
            props.append(
                PropertySummary(
                    uri=prop.uri,
                    label=prop.label(),
                    range_uri=range_uri,
                    range_label=range_label,
                )
            )
    return ClassOut(
        uri=uri,
        labels={lb.lang: lb.value for lb in cls.labels},
        comment={d.lang: d.value for d in cls.comments},
        sub_class_of=list(cls.sub_class_of),
        child_classes=children,
        applicable_properties=props,
    )


def is_ancestor(tax: Taxonomy, child_uri: str, candidate_ancestor: str) -> bool:
    """Return True if candidate_ancestor is an ancestor of child_uri."""
    visited: set[str] = set()
    queue: list[str] = list(
        tax.owl_classes[child_uri].sub_class_of if child_uri in tax.owl_classes else []
    )
    while queue:
        current = queue.pop()
        if current == candidate_ancestor:
            return True
        if current not in visited:
            visited.add(current)
            cls = tax.owl_classes.get(current)
            if cls:
                queue.extend(cls.sub_class_of)
    return False


def add_individual(tax: Taxonomy, body: IndividualIn) -> str:
    """Create the individual described by *body* and return its new URI."""
    if body.class_uri not in tax.owl_classes:
        raise Refused(f"Unknown class URI: {body.class_uri}", status=422)
    hint = body.local_name or (slugify(body.labels[0].value) if body.labels else INDIVIDUAL)
    new_uri = unique_uri(tax, namespace(tax), hint)
    tax.owl_individuals[new_uri] = OWLIndividual(
        uri=new_uri,
        labels=[Label(lang=lb.lang, value=lb.value, type=LabelType.PREF) for lb in body.labels],
        types=[body.class_uri],
        property_values=[(pv.property_uri, pv.target_uri) for pv in body.property_values],
        schema_urls=list(body.schema_urls),
        schema_images=list(body.schema_images),
    )
    return new_uri

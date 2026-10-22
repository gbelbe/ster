"""A query's names compared with what an endpoint declares, before it runs: no question is asked to do it.

Only advice: a name of a namespace the endpoint declares nothing in is not called unknown, and nothing is called
unknown while the part that would declare it was not read.
"""

from __future__ import annotations

import pytest

from ster import schema_check
from ster.live_vocabulary import Declared, Link, LiveFacts

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
OTHER = "https://other.org/vocab/"
ANIMAL, KEEPER, KEPT_BY = f"{NS}Animal", f"{NS}Keeper", f"{NS}keptBy"
FACTS = LiveFacts(
    types=[ANIMAL],
    declared=Declared(predicates=[KEPT_BY], classes=[ANIMAL, KEEPER]),
    links=[Link(KEPT_BY, ANIMAL, KEEPER)],
)
PREFIXES = {"z": NS, "o": OTHER}


def _check(query: str, facts: LiveFacts = FACTS):
    return schema_check.check_declared(query, PREFIXES, facts)


def test_a_misspelt_name_in_a_declared_namespace_is_unknown_with_the_closest_name():
    out = _check("SELECT ?s WHERE { ?s a z:Componnt }", FACTS)

    assert out.unknown == [{"term": "z:Componnt"}]


def test_the_closest_declared_name_is_offered():
    out = _check("SELECT ?s WHERE { ?s a z:Anmal }")

    assert out.unknown == [{"term": "z:Anmal", "did_you_mean": "z:Animal"}]


def test_a_declared_name_is_not_reported():
    assert _check("SELECT ?s WHERE { ?s z:keptBy ?k . ?s a z:Animal }").unknown == []


def test_a_name_written_as_an_iri_is_checked_the_same():
    out = _check(f"SELECT ?s WHERE {{ ?s a <{NS}Nope> }}")

    assert [entry["term"] for entry in out.unknown] == [f"<{NS}Nope>"]


def test_a_name_of_a_namespace_the_endpoint_declares_nothing_in_is_not_called_unknown():
    out = _check("SELECT ?s WHERE { ?s o:whatever ?x }")

    assert out.unknown == []
    assert out.unchecked == ["o:whatever"]


def test_nothing_is_called_unknown_while_the_classes_were_not_read():
    facts = LiveFacts(
        types=[ANIMAL],
        declared=Declared(predicates=[KEPT_BY], classes=None),
        not_read=[("the classes", "x")],
    )

    out = _check("SELECT ?s WHERE { ?s a z:Componnt }", facts)

    assert out.unknown == []
    assert out.unchecked == ["z:Componnt"]


def test_nothing_is_called_unknown_while_the_object_properties_were_not_read():
    facts = LiveFacts(
        types=[ANIMAL],
        declared=Declared(predicates=None, classes=[ANIMAL]),
        not_read=[("the object properties", "x")],
    )

    out = _check("SELECT ?s WHERE { ?s z:eatss ?o }", facts)

    assert out.unknown == []
    assert out.unchecked == ["z:eatss"]


def test_a_query_without_names_has_nothing_to_compare():
    out = _check("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")

    assert out.unknown == [] and out.unchecked == []


def test_a_name_is_written_with_the_longest_prefix_that_covers_it_regression():
    # Root cause: the first prefix whose namespace began the IRI won, so a name under a nested namespace was
    # suggested through its parent's prefix ("p:zoo#Animal" instead of "z:Animal").
    parent = "https://example.org/"
    prefixes = {"p": parent, "z": NS}

    assert schema_check._text_of(ANIMAL, prefixes) == "z:Animal"
    out = schema_check.check_declared(f"SELECT ?s WHERE {{ ?s a <{NS}Animl> }}", prefixes, FACTS)
    assert out.unknown[0]["did_you_mean"] == "z:Animal"

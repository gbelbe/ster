"""What one pass over a store tells the vocabulary: the predicates, the types, the subjects and the languages."""

from __future__ import annotations

import pyoxigraph as ox
import pytest

from ster import mcp_context as mc

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

EX = "https://example.org/"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
BINDINGS = {"ex": EX}


def facts_of(turtle: str):
    store = ox.Store()
    store.bulk_load(turtle.encode(), format=ox.RdfFormat.TURTLE)
    return mc._facts_from_store(store, BINDINGS)


PREFIX = "@prefix ex: <https://example.org/> .\n"


def test_the_predicates_are_ranked_by_use_with_the_type_predicate_among_them():
    facts = facts_of(PREFIX + "ex:a a ex:T ; ex:p 'x' , 'y' , 'z' .\nex:b a ex:T .\n")

    assert facts.predicates == [EX + "p", RDF_TYPE]


def test_a_type_is_counted_per_subject_and_the_most_used_comes_first():
    facts = facts_of(PREFIX + "ex:a a ex:T , ex:U .\nex:b a ex:U .\nex:c a ex:U .\n")

    assert facts.types == [EX + "U", EX + "T"]


def test_only_a_named_object_of_the_type_predicate_is_a_type():
    facts = facts_of(PREFIX + 'ex:a a "not a class" ; ex:p ex:T .\n_:b a ex:T .\n')

    assert facts.types == [EX + "T"]  # the blank node's own type counts; ex:p's object is no type


def test_only_a_named_subject_is_a_subject():
    facts = facts_of(PREFIX + "ex:a ex:p 1 .\n_:blank ex:p 2 .\n")

    assert facts.subjects == {EX + "a"}


def test_the_languages_are_those_of_the_literals_sorted_and_without_repeats():
    facts = facts_of(PREFIX + "ex:a ex:p 'x'@fr , 'y'@de , 'z'@fr , 'plain' .\nex:b ex:q ex:a .\n")

    assert facts.languages == ["de", "fr"]


def test_an_object_that_is_a_name_has_no_language():
    assert facts_of(PREFIX + "ex:a ex:p ex:b .\n").languages == []


def test_an_empty_store_has_no_facts():
    facts = facts_of("")

    assert (facts.predicates, facts.types, facts.subjects, facts.languages) == ([], [], set(), [])


def test_the_prefixes_are_the_bindings_the_graph_was_given_and_names_are_written_with_them():
    facts = facts_of(PREFIX + "ex:a ex:p 1 .\n")

    assert (("ex"), EX) in facts.prefixes
    assert facts.normalize(EX + "thing") == "ex:thing"


SHAPE = (
    PREFIX
    + "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    + "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
    + "ex:owns rdfs:domain ex:Person ; rdfs:range ex:Pet .\n"
    + "ex:age rdfs:domain ex:Person ; rdfs:range xsd:integer .\n"
    + "ex:orphan rdfs:domain ex:Person .\n"
    + "ex:ann a ex:Person ; ex:owns ex:rex .\n"
    + "ex:rex a ex:Pet .\n"
)
SHAPE_EXTRAS = {
    "links": [{"predicate": "ex:owns", "from": "ex:Person", "to": "ex:Pet"}],
    "attributes": [{"predicate": "ex:age", "from": "ex:Person", "to": "xsd:integer"}],
    "examples": {"ex:Person": EX + "ann", "ex:Pet": EX + "rex"},
    "not_read": [],
}


def test_a_store_tells_where_each_property_goes_and_an_example_of_each_type():
    assert facts_of(SHAPE).extras == SHAPE_EXTRAS


def test_a_graph_tells_the_same_shape_as_a_store():
    from rdflib import Graph

    graph = Graph()
    graph.parse(data=SHAPE, format="turtle")

    assert mc._facts_from_graph(graph).extras == SHAPE_EXTRAS


def test_a_domain_or_range_that_is_a_text_is_no_shape():
    facts = facts_of(
        PREFIX
        + "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        + "ex:p rdfs:domain 'text' ; rdfs:range 'text' .\n"
    )

    assert facts.extras["links"] == [] and facts.extras["attributes"] == []

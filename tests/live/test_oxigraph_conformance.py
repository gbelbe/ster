"""What ster's live-endpoint code gives against a real Oxigraph store, not a canned reply.

The same questions a deployment of the MCP and the API over a SPARQL endpoint asks: run a query a page at a time,
read the vocabulary, the overview, one entity, search by label. Only the SPARQL protocol and SPARQL 1.1 are relied
on, so these cases are the contract any store must meet; a second store is one more fixture.
"""

from __future__ import annotations

import pytest
import rdflib

from ster import live_entity, live_overview, live_search, live_vocabulary
from ster.live_source import LiveSource
from ster.query_fault import QUERY_ERROR
from ster.query_shaping import Window
from ster.sparql_endpoint import EndpointSource
from ster.sparql_query import run_query_on_graph
from tests.support.oxigraph_endpoint import OxigraphEndpoint

NS = "https://example.org/zoo#"
TENT = NS + "Tent"
DOME = NS + "Dome"
SCHEME = NS + "Shelters"
ANIMAL = NS + "Animal"
PAGE = 2
TURTLE = f"""
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix : <{NS}> .
:Shelters a skos:ConceptScheme ; skos:prefLabel "Shelters"@en .
:Tent a skos:Concept ; skos:prefLabel "Tent"@en ; skos:inScheme :Shelters .
:Dome a skos:Concept ; skos:prefLabel "Dome"@en ; skos:broader :Tent ; skos:inScheme :Shelters .
:Yurt a skos:Concept ; skos:prefLabel "Yurt"@en ; skos:broader :Tent ; skos:inScheme :Shelters .
:Animal a owl:Class ; rdfs:label "Animal"@en .
:Dog a owl:Class ; rdfs:subClassOf :Animal ; rdfs:label "Dog"@en .
"""
CONCEPTS = "SELECT ?s WHERE { ?s a <http://www.w3.org/2004/02/skos/core#Concept> } ORDER BY ?s"
DOME_TRIPLES = 4  # its type, label, broader and scheme
SCHEMES = 1
CLASSES = 2


@pytest.fixture
def endpoint():
    server = OxigraphEndpoint(TURTLE)
    yield server
    server.close()


def _source(server: OxigraphEndpoint) -> EndpointSource:
    return EndpointSource(server.url, live=True)


def _run(server: OxigraphEndpoint, query: str, window: Window | None = None):
    return LiveSource(_source(server)).run(query, window, None)


def test_a_select_answers_its_columns_and_rows(endpoint) -> None:
    answer = _run(endpoint, CONCEPTS)

    assert answer.result.columns == ["s"]
    assert [row[0] for row in answer.page.rows] == [DOME, TENT, NS + "Yurt"]
    assert answer.page.has_more is False


def test_a_window_pages_through_the_rows_without_a_total(endpoint) -> None:
    first = _run(endpoint, CONCEPTS, Window(PAGE, 0))
    second = _run(endpoint, CONCEPTS, Window(PAGE, PAGE))

    assert [row[0] for row in first.page.rows] == [DOME, TENT]
    assert first.page.has_more is True
    assert first.page.total is None
    assert [row[0] for row in second.page.rows] == [NS + "Yurt"]
    assert second.page.has_more is False


def test_the_endpoint_is_asked_for_the_page_not_the_graph(endpoint) -> None:
    _run(endpoint, CONCEPTS, Window(PAGE, 0))

    assert endpoint.queries[-1].endswith(f"LIMIT {PAGE + 1}")


def test_an_ask_answers_a_boolean(endpoint) -> None:
    answer = _run(endpoint, f"ASK {{ <{TENT}> ?p ?o }}")

    assert answer.result.query_type == "ASK"
    assert answer.result.columns == ["result"]
    assert answer.page.rows == [["true"]]


def test_a_construct_answers_triples_one_cell_a_row(endpoint) -> None:
    answer = _run(endpoint, f"CONSTRUCT {{ <{DOME}> ?p ?o }} WHERE {{ <{DOME}> ?p ?o }}")

    assert answer.result.columns == ["triple"]
    assert len(answer.page.rows) == DOME_TRIPLES


def test_an_update_is_refused_before_it_reaches_the_store(endpoint) -> None:
    answer = _run(endpoint, f"DROP GRAPH <{NS}g>")

    assert answer.result.code == QUERY_ERROR
    assert "SELECT, ASK, CONSTRUCT and DESCRIBE" in answer.result.error
    assert endpoint.queries == []


def test_a_query_the_store_rejects_is_a_failure_not_an_exception(endpoint) -> None:
    answer = _run(endpoint, "SELECT ?s WHERE { ?s ?p")

    assert answer.result.code == QUERY_ERROR
    assert "400" in answer.result.error
    assert answer.page.rows == []
    assert len(endpoint.queries) == 1  # the store was asked, and it was the store that said no


def test_a_select_answers_what_a_local_graph_answers(endpoint) -> None:
    local = rdflib.Graph()
    local.parse(data=TURTLE, format="turtle")

    asked = _run(endpoint, CONCEPTS).result
    at_home = run_query_on_graph(local, CONCEPTS)

    assert (asked.columns, asked.rows, asked.query_type) == (
        at_home.columns,
        at_home.rows,
        at_home.query_type,
    )


def test_an_ask_answers_what_a_local_graph_answers(endpoint) -> None:
    local = rdflib.Graph()
    local.parse(data=TURTLE, format="turtle")
    ask = f"ASK {{ <{TENT}> ?p ?o }}"

    asked = _run(endpoint, ask).result
    at_home = run_query_on_graph(local, ask)

    assert (asked.columns, asked.rows) == (at_home.columns, at_home.rows)


def test_the_vocabulary_lists_what_the_store_declares(endpoint) -> None:
    facts = live_vocabulary.facts_of(_source(endpoint))

    assert SCHEME in (facts.schemes or [])
    assert ANIMAL in (facts.classes or [])
    assert facts.not_read == []


def test_the_overview_counts_the_classes_and_schemes(endpoint) -> None:
    overview = live_overview.live_overview(live_vocabulary.facts_of(_source(endpoint)))

    assert overview["counts"]["schemes"] == SCHEMES
    assert overview["counts"]["classes"] == CLASSES
    assert overview["schema"]["complete"] is True


def test_an_entity_sheet_is_read_from_its_own_triples(endpoint) -> None:
    sheet = live_entity.entity(_source(endpoint), DOME)

    assert sheet["uri"] == DOME
    assert sheet["kind"] == "concept"


def test_a_search_finds_a_declared_name(endpoint) -> None:
    found = live_search.search(_source(endpoint), "animal", 10, None)

    assert ANIMAL in [hit["uri"] for hit in found.hits]


def test_a_search_finds_an_instance_by_its_label(endpoint) -> None:
    found = live_search.search(_source(endpoint), "yurt", 10, None)

    assert NS + "Yurt" in [hit["uri"] for hit in found.hits]

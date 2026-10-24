"""A graph view built from a CONSTRUCT: run at the endpoint on a live session, here on a file, drawn alike.

The graph view and a tool's ``run_sparql`` ask the session's own source, so a CONSTRUCT that works on one kind of
session works on the other; what is pinned here is that the two draw the same graph and fail in the same words.
"""

from __future__ import annotations

import time

import pytest

from ster import live_source, store
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from ster.sparql_query import run_query_on_taxonomy
from ster.viz_vowl import graph_from_query
from tests.support.mcp_calls import call_tool

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
ZOO = f"""@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <{NS}> .
ex:Animal a owl:Class ; rdfs:label "Animal" .
ex:Dog a owl:Class ; rdfs:label "Dog" ; rdfs:subClassOf ex:Animal .
ex:Cat a owl:Class ; rdfs:label "Cat" ; rdfs:subClassOf ex:Animal .
ex:rex a ex:Dog ; rdfs:label "Rex" .
""".encode()
EVERYTHING = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
CLASSES = f"""PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
CONSTRUCT {{ ?c a owl:Class . ?c rdfs:label ?l . ?c rdfs:subClassOf ?p }}
WHERE {{
  ?c a ?t . FILTER(?t IN (owl:Class, rdfs:Class))
  FILTER(STRSTARTS(STR(?c), "{NS}"))
  OPTIONAL {{ ?c rdfs:label ?l }}
  OPTIONAL {{ ?c rdfs:subClassOf ?p . FILTER(isIRI(?p)) }}
}}"""
DESCRIBE = f"DESCRIBE <{NS}Dog>"
NOTHING = f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ ?s <{NS}nothing> ?o }}"
SHAPES = [EVERYTHING, CLASSES, DESCRIBE, NOTHING]
SUBCLASS = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
SHORT_WAIT_S = 0.5
SLOW_ANSWER_S = 1.5
CAP = live_source.LIVE_ROW_CAP
SUBCLASS_LINKS = 2
SERVER_ERROR = 500


def _turtle(data: bytes | str):
    body = data if isinstance(data, bytes) else data.encode()

    def reply(query: str):
        if query.lstrip().upper().startswith(("CONSTRUCT", "DESCRIBE", "PREFIX")):
            return 200, "text/turtle", body
        return (
            200,
            "application/sparql-results+json",
            b'{"head":{"vars":[]},"results":{"bindings":[]}}',
        )

    return reply


def _live(servers, reply) -> tuple[object, Taxonomy]:
    server = servers(reply)
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(server.url))
    return server, taxonomy


def _local() -> Taxonomy:
    return store.taxonomy_from_bytes(ZOO)


def _as_turtle(taxonomy: Taxonomy, query: str) -> str:
    """What the endpoint would answer to *query*: the triples a local run returns, written as N-Triples."""
    rows = run_query_on_taxonomy(taxonomy, query).rows
    return "\n".join(f"{row[0]} ." for row in rows)


def _shape(graph: dict) -> tuple[list, list]:
    nodes = sorted((n["id"], n["label"], n["type"]) for n in graph["nodes"])
    edges = sorted((e["source"], e["target"], e["type"]) for e in graph["edges"])
    return nodes, edges


def _chain(length: int) -> str:
    return "\n".join(f"<{NS}C{i}> {SUBCLASS} <{NS}C{i + 1}> ." for i in range(length))


# ── the same graph, live and local ────────────────────────────────────────────


def test_a_construct_is_sent_to_the_endpoint_as_written(servers):
    server, taxonomy = _live(servers, _turtle(_as_turtle(_local(), CLASSES)))

    graph_from_query(taxonomy, CLASSES)

    assert [r["query"] for r in server.requests] == [CLASSES]


@pytest.mark.parametrize("query", SHAPES)
def test_a_construct_draws_the_same_graph_live_and_local(servers, query):
    local = _local()
    _server, taxonomy = _live(servers, _turtle(_as_turtle(local, query)))

    drawn_live = graph_from_query(taxonomy, query)
    drawn_local = graph_from_query(local, query)

    assert "error" not in drawn_live
    assert _shape(drawn_live) == _shape(drawn_local)


def test_the_classes_are_drawn_with_their_names_and_subclass_links(servers):
    _server, taxonomy = _live(servers, _turtle(_as_turtle(_local(), CLASSES)))

    graph = graph_from_query(taxonomy, CLASSES)

    nodes, edges = _shape(graph)
    assert {(label, kind) for _id, label, kind in nodes} == {
        ("Animal", "class"),
        ("Dog", "class"),
        ("Cat", "class"),
    }
    assert {kind for _s, _t, kind in edges} == {"subClassOf"}
    assert len(edges) == SUBCLASS_LINKS


def test_nothing_found_is_an_empty_graph_not_an_error(servers):
    _server, taxonomy = _live(servers, _turtle(""))

    graph = graph_from_query(taxonomy, NOTHING)

    assert graph["nodes"] == []
    assert "error" not in graph


def test_run_sparql_returns_the_same_triples_live_and_local(servers):
    local = _local()
    _server, taxonomy = _live(servers, _turtle(_as_turtle(local, CLASSES)))

    live = call_tool(taxonomy, "run_sparql", query=CLASSES)
    here = call_tool(local, "run_sparql", query=CLASSES)

    assert live["columns"] == here["columns"] == ["triple"]
    assert sorted(live["rows"]) == sorted(here["rows"])


# ── the cap ───────────────────────────────────────────────────────────────────


def test_a_graph_over_the_cap_is_cut_and_says_so(servers):
    _server, taxonomy = _live(servers, _turtle(_chain(CAP + 1)))

    graph = graph_from_query(taxonomy, EVERYTHING)

    assert len(graph["edges"]) == CAP
    assert graph["truncated"] is True


def test_a_graph_within_the_cap_is_not_cut(servers):
    _server, taxonomy = _live(servers, _turtle(_chain(CAP)))

    graph = graph_from_query(taxonomy, EVERYTHING)

    assert len(graph["edges"]) == CAP
    assert not graph.get("truncated")


def test_a_local_graph_is_drawn_whole_and_never_cut():
    graph = graph_from_query(_local(), EVERYTHING)

    assert not graph.get("truncated")


# ── failures are told ─────────────────────────────────────────────────────────


def _failing(_query: str):
    return SERVER_ERROR, "text/plain", b"NOT YET IMPLEMENTED"


def test_a_server_error_is_the_graphs_error_with_the_engine_note(servers):
    _server, taxonomy = _live(servers, _failing)

    graph = graph_from_query(taxonomy, EVERYTHING)

    assert graph["nodes"] == []
    assert "engine failed" in graph["error"]
    assert graph["code"] == "query_error"


def test_a_timeout_is_the_graphs_error(servers, monkeypatch):
    monkeypatch.setattr(live_source, "LIVE_TIMEOUT_S", SHORT_WAIT_S)
    _server, taxonomy = _live(
        servers, lambda _q: time.sleep(SLOW_ANSWER_S) or (200, "text/plain", b"")
    )

    graph = graph_from_query(taxonomy, EVERYTHING)

    assert graph["nodes"] == []
    assert "did not answer within" in graph["error"]
    assert graph["code"] == "timeout"


def test_two_timeouts_make_the_next_graph_query_refused_without_sending_it(servers, monkeypatch):
    monkeypatch.setattr(live_source, "LIVE_TIMEOUT_S", SHORT_WAIT_S)
    server, taxonomy = _live(
        servers, lambda _q: time.sleep(SLOW_ANSWER_S) or (200, "text/plain", b"")
    )
    for _ in range(2):
        graph_from_query(taxonomy, EVERYTHING)
    sent = len(server.requests)

    graph = graph_from_query(taxonomy, EVERYTHING)

    assert graph["code"] == "endpoint_overloaded"
    assert len(server.requests) == sent


def test_an_answer_that_is_not_rdf_is_the_graphs_error(servers):
    _server, taxonomy = _live(servers, lambda _q: (200, "text/html", b"<html>log in</html>"))

    graph = graph_from_query(taxonomy, EVERYTHING)

    assert graph["nodes"] == []
    assert "RDF" in graph["error"]


def test_a_select_asked_of_the_graph_view_on_a_live_session_is_told_it_is_not_a_graph(servers):
    _server, taxonomy = _live(servers, _turtle(""))

    graph = graph_from_query(taxonomy, "SELECT ?s WHERE { ?s ?p ?o } LIMIT 1")

    assert graph["error"] == "The graph view draws a CONSTRUCT or DESCRIBE query."
    assert graph["code"] == "query_error"

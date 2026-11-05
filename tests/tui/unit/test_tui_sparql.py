"""The query screen runs queries through a port; without an engine every query is answered with why not."""

from __future__ import annotations

from ster.sparql_runner import GraphQueryRunner
from ster.sparql_types import QueryResult
from ster.tui import query, sparql


class _Engine:
    def run(self, graph, sparql_text):
        return QueryResult(columns=["x"], rows=[[f"{graph}|{sparql_text}"]])


def test_without_an_engine_a_query_is_answered_with_why_not(monkeypatch) -> None:
    monkeypatch.setattr(sparql, "_installed", None)

    result = sparql.current().run(object(), "SELECT 1")

    assert result.error == sparql.NOT_INSTALLED
    assert result.rows == []


def test_an_installed_engine_is_the_one_asked(monkeypatch) -> None:
    monkeypatch.setattr(sparql, "_installed", None)  # put back after the test
    engine = _Engine()
    sparql.install(engine)

    assert sparql.current() is engine


def test_the_query_screen_module_runs_on_the_graph_it_is_given_through_the_engine(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sparql, "_installed", _Engine())

    assert query.run_on_graph("G", "ASK {}").rows == [["G|ASK {}"]]


def test_the_real_engine_runs_a_select_on_a_graph() -> None:
    import rdflib

    graph = rdflib.Graph()
    graph.add((rdflib.URIRef("https://example.org/a"), rdflib.RDF.type, rdflib.OWL.Class))

    result = GraphQueryRunner().run(
        graph, "SELECT ?s WHERE { ?s a <http://www.w3.org/2002/07/owl#Class> }"
    )

    assert result.error == ""
    assert result.rows == [["https://example.org/a"]]

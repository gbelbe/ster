"""The real view catalog answers with the numbers and addresses the front-end used to compute itself."""

from __future__ import annotations

import rdflib

from ster.sparql_query import QueryResult
from ster.view_catalog import ApiViews

MAP = "map"
TIMELINE = "timeline"
GRAPH = "graph"
HOST = "http://127.0.0.1"
PORT = 9321
SPARQL = "SELECT ?lat ?long WHERE { ?s ?p ?o }"
FOCUS = "https://example.org/v#Nantes"
COORDINATES = ["lat", "long"]
TWO_ROWS = [["47.21", "-1.55"], ["48.39", "-4.49"]]
PLACED = 2
TRIPLES = 3


class _Viewer:
    def address(self) -> tuple[str, int]:
        return (HOST, PORT)


def _catalog() -> ApiViews:
    return ApiViews(_Viewer())  # type: ignore[arg-type]


def test_two_rows_with_coordinates_are_two_places_on_the_map() -> None:
    result = QueryResult(COORDINATES, TWO_ROWS)

    assert _catalog().count(MAP, rdflib.Graph(), result) == PLACED


def test_rows_without_coordinates_are_no_places_on_the_map() -> None:
    result = QueryResult(["name"], [["Nantes"]])

    assert _catalog().count(MAP, rdflib.Graph(), result) == 0


def test_a_construct_with_triples_counts_each_triple_for_the_graph() -> None:
    result = QueryResult(["triple"], [["a"], ["b"], ["c"]], query_type="CONSTRUCT")

    assert _catalog().count(GRAPH, None, result) == TRIPLES


def test_a_select_counts_nothing_for_the_graph() -> None:
    result = QueryResult(["x"], [["a"]])

    assert _catalog().count(GRAPH, None, result) == 0


def test_a_construct_with_no_rows_counts_nothing_for_the_graph() -> None:
    assert _catalog().count(GRAPH, None, QueryResult(["triple"], [], query_type="CONSTRUCT")) == 0


def test_the_timeline_counts_what_the_time_rows_can_place() -> None:
    result = QueryResult(["name"], [["Nantes"]])

    assert _catalog().count(TIMELINE, rdflib.Graph(), result) == 0


def test_the_map_address_carries_the_query_and_the_focus() -> None:
    url = _catalog().url(MAP, SPARQL, FOCUS)

    assert "/views/map/?q=SELECT" in url
    assert url.endswith("&focus=https%3A//example.org/v%23Nantes")


def test_the_map_address_has_no_focus_when_none_is_given() -> None:
    assert "focus" not in _catalog().url(MAP, SPARQL)


def test_the_timeline_address_is_on_the_port_the_viewer_gave() -> None:
    url = _catalog().url(TIMELINE, SPARQL)

    assert url.startswith(f"{HOST}:{PORT}/views/timeline/?q=SELECT")
    assert "focus" not in url


def test_the_timeline_address_carries_the_focus() -> None:
    assert (
        _catalog().url(TIMELINE, SPARQL, FOCUS).endswith("&focus=https%3A//example.org/v%23Nantes")
    )


def test_the_graph_address_is_the_graph_tools() -> None:
    assert "/views/graph/?q=SELECT" in _catalog().url(GRAPH, SPARQL)


def test_the_catalog_lists_its_three_views_in_order() -> None:
    assert _catalog().names() == [GRAPH, MAP, TIMELINE]

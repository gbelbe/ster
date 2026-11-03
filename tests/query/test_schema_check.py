"""Which names a query uses appear nowhere in the graph, and what was probably meant.

Only ever a hint: a doubt (the engine failing, a source raising) is never reported as an unknown name.
"""

from __future__ import annotations

import pytest

from ster import schema_check
from ster.graph_source import Answer
from ster.query_shaping import TERM_CAP, Page, Window
from ster.sparql_query import QueryResult

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
PREFIXES = {"zoo": NS}
NAMES_IN_THE_QUERY = 3  # a, p, b
KNOWN = ["zoo:hasTail", "zoo:eats", "<https://other.org/p>"]


class Graph:
    """A source that answers an ASK about a name by whether the name is in a set; records what it was asked."""

    def __init__(self, present: set[str], error: str = "", boom: Exception | None = None) -> None:
        self.present, self.error, self.boom = present, error, boom
        self.asked: list[str] = []
        self.timeouts: list[float | None] = []

    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer:
        self.asked.append(query)
        self.timeouts.append(timeout)
        if self.boom:
            raise self.boom
        found = any(f"<{iri}>" in query for iri in self.present)
        result = QueryResult(
            columns=[], rows=[["true" if found else "false"]], query_type="ASK", error=self.error
        )
        return Answer(result, Page(rows=result.rows, total=1, has_more=False, offset=0))


def _unknown(graph: Graph, query: str, known=KNOWN) -> list[dict]:
    return schema_check.unknown_terms(graph, query, PREFIXES, known)


def test_a_name_that_is_nowhere_in_the_graph_is_reported():
    out = _unknown(Graph(set()), "SELECT ?s WHERE { ?s zoo:hasTial ?o }")

    assert [entry["term"] for entry in out] == ["zoo:hasTial"]


def test_a_name_that_is_in_the_graph_is_not_reported():
    graph = Graph({NS + "hasTail"})

    assert _unknown(graph, "SELECT ?s WHERE { ?s zoo:hasTail ?o }") == []


def test_the_closest_known_name_is_offered_with_it():
    out = _unknown(Graph(set()), "SELECT ?s WHERE { ?s zoo:hasTial ?o }")

    assert out == [{"term": "zoo:hasTial", "did_you_mean": "zoo:hasTail"}]


def test_a_name_that_resembles_nothing_is_reported_without_a_suggestion():
    out = _unknown(Graph(set()), "SELECT ?s WHERE { ?s zoo:qqqqqqq ?o }")

    assert out == [{"term": "zoo:qqqqqqq"}]


def test_each_name_is_asked_about_on_its_own_and_only_once():
    graph = Graph(set())

    _unknown(graph, "SELECT * WHERE { zoo:a zoo:p zoo:a . zoo:b zoo:p ?o }")

    assert len(graph.asked) == NAMES_IN_THE_QUERY
    assert all(query.startswith("ASK") for query in graph.asked)


def test_the_question_asked_looks_for_the_name_in_every_position():
    graph = Graph(set())

    _unknown(graph, "SELECT ?s WHERE { ?s zoo:p ?o }")

    assert graph.asked == [
        f"ASK {{ {{ <{NS}p> ?p ?o }} UNION {{ ?s <{NS}p> ?o }} UNION {{ ?s ?p <{NS}p> }} }}"
    ]


def test_a_query_with_no_names_asks_nothing():
    graph = Graph(set())

    assert _unknown(graph, "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }") == []
    assert graph.asked == []


def test_no_more_than_the_cap_of_names_are_checked():
    graph = Graph(set())
    body = " ".join(f"zoo:t{i} ?p ?o ." for i in range(TERM_CAP + 4))

    _unknown(graph, f"SELECT * WHERE {{ {body} }}")

    assert len(graph.asked) == TERM_CAP


def test_an_engine_error_while_checking_is_not_reported_as_unknown():
    assert _unknown(Graph(set(), error="boom"), "SELECT ?s WHERE { ?s zoo:p ?o }") == []


def test_a_source_that_raises_while_checking_is_not_reported_as_unknown():
    graph = Graph(set(), boom=RuntimeError("gone"))

    assert _unknown(graph, "SELECT ?s WHERE { ?s zoo:p ?o }") == []


def test_names_written_as_iris_are_checked_too():
    out = _unknown(Graph(set()), "SELECT ?s WHERE { ?s <https://other.org/q> ?o }")

    assert [entry["term"] for entry in out] == ["<https://other.org/q>"]


class Bounded(Graph):
    """A source that can be given a wait of its own, and records the ones it was given."""

    def __init__(self, present: set[str]) -> None:
        super().__init__(present)
        self.bounds: list[float] = []

    def bounded(self, seconds: float) -> Graph:
        self.bounds.append(seconds)
        return self


def test_the_check_of_a_name_never_waits_longer_than_its_own_bound_regression():
    # Root cause: a live source waits its own minute whatever the caller asks, so the 5 s check could take
    # a minute for each name of the query.
    graph = Bounded(set())

    _unknown(graph, "SELECT ?s WHERE { ?s zoo:hasTail ?o }")

    assert graph.bounds == [schema_check.CHECK_TIMEOUT_S]


def test_a_name_whose_check_failed_is_told_as_unchecked_not_as_known():
    out = schema_check.check_terms(
        Graph(set(), error="boom"), "SELECT ?s WHERE { ?s zoo:p ?o }", PREFIXES, KNOWN
    )

    assert out.unknown == []
    assert out.unchecked == ["zoo:p"]


def test_a_name_whose_source_raised_is_told_as_unchecked():
    graph = Graph(set(), boom=RuntimeError("gone"))

    out = schema_check.check_terms(graph, "SELECT ?s WHERE { ?s zoo:p ?o }", PREFIXES, KNOWN)

    assert out.unchecked == ["zoo:p"]


def test_names_that_were_checked_are_not_told_as_unchecked():
    out = schema_check.check_terms(
        Graph({NS + "p"}), "SELECT ?s WHERE { ?s zoo:p ?o . ?s zoo:q ?o }", PREFIXES, KNOWN
    )

    assert [entry["term"] for entry in out.unknown] == ["zoo:q"]
    assert out.unchecked == []


def test_the_ask_of_a_name_is_given_the_check_bound():
    graph = Graph(set())

    _unknown(graph, "SELECT ?s WHERE { ?s zoo:hasTail ?o }")

    assert graph.timeouts and set(graph.timeouts) == {schema_check.CHECK_TIMEOUT_S}

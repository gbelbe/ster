"""``run_query``: the answer to a query with no view in it, apart from the links offered for it."""

from __future__ import annotations

import pytest

from ster import mcp_context as mc
from ster.model import Taxonomy
from ster.sparql_query import QueryResult
from ster.view_payload import payload_with_view

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

QUERY = "SELECT ?s WHERE { ?s ?p ?o }"
SUBJECT = "https://example.org/zoo#Dog"
ERROR, ANNOTATE = "error", "ster.view_links.annotate"


def _engine_returns(monkeypatch, result: QueryResult) -> None:
    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", lambda *_a, **_k: result)


def _refuse_views(monkeypatch) -> None:
    def refuse(*_args):
        raise AssertionError("a view was built")

    monkeypatch.setattr(ANNOTATE, refuse)


def test_the_run_alone_answers_with_data_and_no_view_field(monkeypatch):
    _engine_returns(monkeypatch, QueryResult(columns=["s"], rows=[[SUBJECT]]))

    payload, result = mc.run_query(Taxonomy(), QUERY, {})

    assert payload["rows"] == [[SUBJECT]]
    assert payload["columns"] == ["s"]
    assert not [key for key in payload if key.startswith("view")]
    assert result.rows == [[SUBJECT]]


def test_the_run_alone_never_asks_for_a_view(monkeypatch):
    _engine_returns(monkeypatch, QueryResult(columns=["s"], rows=[[SUBJECT]]))
    _refuse_views(monkeypatch)

    mc.run_query(Taxonomy(), QUERY, {})


def test_a_refused_query_gives_the_failure_and_no_result():
    payload, result = mc.run_query(Taxonomy(), "DELETE WHERE { ?s ?p ?o }", {})

    assert result is None
    assert payload[ERROR] == "read_only"


def test_a_query_that_fails_gives_the_failure_and_no_result(monkeypatch):
    _engine_returns(monkeypatch, QueryResult(columns=[], rows=[], error="boom"))

    payload, result = mc.run_query(Taxonomy(), QUERY, {})

    assert result is None
    assert payload[ERROR] == "query_error"
    assert payload["message"] == "boom"


def test_a_failed_query_is_returned_by_payload_with_view_without_a_view(monkeypatch):
    _engine_returns(monkeypatch, QueryResult(columns=[], rows=[], error="boom"))
    _refuse_views(monkeypatch)

    assert payload_with_view(Taxonomy(), QUERY, "map")[ERROR] == "query_error"

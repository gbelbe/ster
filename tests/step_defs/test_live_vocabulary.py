"""BDD step definitions for tests/features/mcp/live_vocabulary.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenarios, then, when

from ster import live_vocabulary
from ster import mcp_server as ms
from ster.api import SSEBroadcaster, create_app
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests._fake_endpoint import FakeEndpoint
from tests.unit.test_live_vocabulary import _reply

scenarios("../features/mcp/live_vocabulary.feature")

NS = "https://example.org/zoo#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
TOKEN = "t"
LOCAL = {"Authorization": f"Bearer {TOKEN}", "Origin": "https://localhost:8000"}
EXPIRED = live_vocabulary.LIFETIME_S + 1


@pytest.fixture
def ctx(monkeypatch) -> Any:
    live_vocabulary.forget_all()
    state: dict[str, Any] = {"reply": _reply, "moment": [1000.0]}
    monkeypatch.setattr(live_vocabulary, "_now", lambda: state["moment"][0])
    yield state
    live_vocabulary.forget_all()
    if "server" in state:
        state["server"].close()


def _taxonomy(ctx: dict[str, Any]) -> Taxonomy:
    if "server" not in ctx:
        ctx["server"] = FakeEndpoint(ctx["reply"])
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(ctx["server"].url))
    return taxonomy


def _ask(ctx: dict[str, Any]) -> None:
    params = {"name": "get_vocabulary", "arguments": {}}
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, _taxonomy(ctx)
    )
    assert reply is not None
    ctx["answer"] = json.loads(reply["result"]["content"][0]["text"])


@given("a live SPARQL endpoint that names its types and predicates")  # noqa: V103
def counting_endpoint(ctx: dict[str, Any]) -> None:
    ctx["reply"] = _reply


@given("the endpoint refuses to answer")  # noqa: V103
def refuses(ctx: dict[str, Any]) -> None:
    ctx["reply"] = (400, "text/plain", b"too heavy to list")


@when("an agent asks for the vocabulary")  # noqa: V103
def ask(ctx: dict[str, Any]) -> None:
    _ask(ctx)


@when("an agent asks for the vocabulary twice")  # noqa: V103
def ask_twice(ctx: dict[str, Any]) -> None:
    _ask(ctx)
    ctx["sent"] = len(ctx["server"].requests)
    _ask(ctx)


@when("an agent asks for the vocabulary and the remembered answer has expired")  # noqa: V103
def ask_after_expiry(ctx: dict[str, Any]) -> None:
    _ask(ctx)
    ctx["sent"] = len(ctx["server"].requests)
    ctx["moment"][0] += EXPIRED
    _ask(ctx)


@when("a page asks the REST API for the vocabulary")  # noqa: V103
def rest(ctx: dict[str, Any]) -> None:
    app = create_app(_taxonomy(ctx), TOKEN, SSEBroadcaster(), lambda _t: None)
    ctx["rest"] = TestClient(app).get("/api/vocabulary", headers=LOCAL).json()


@then("the predicates are the names the endpoint gave, with no count")  # noqa: V103
def predicates(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["predicates"] == [
        "skos:prefLabel",
        "<https://example.org/zoo#eats>",
        "<https://example.org/zoo#lives>",
    ]


@then("the types are the names the endpoint gave, with no count")  # noqa: V103
def types(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["types"] == ["skos:Concept", "skos:ConceptScheme"]


@then("the shape says the graph is a SKOS taxonomy")  # noqa: V103
def shape(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["shape"] == "skos"


@then("every request the endpoint received is a bounded distinct")  # noqa: V103
def bounded(ctx: dict[str, Any]) -> None:
    queries = [r["query"] for r in ctx["server"].requests]
    assert queries
    assert all(q.startswith("SELECT DISTINCT") and "LIMIT" in q for q in queries)
    assert not any("COUNT" in q or "GROUP BY" in q for q in queries)


@then("the endpoint received its requests only once")  # noqa: V103
def only_once(ctx: dict[str, Any]) -> None:
    assert len(ctx["server"].requests) == ctx["sent"]


@then("the endpoint is asked again")  # noqa: V103
def asked_again(ctx: dict[str, Any]) -> None:
    assert len(ctx["server"].requests) == 2 * ctx["sent"]


@then("the answer is an error naming the endpoint's complaint")  # noqa: V103
def error(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "endpoint_error"
    assert "too heavy to list" in ctx["answer"]["message"]


@then("the REST predicates are the names the endpoint gave")  # noqa: V103
def rest_predicates(ctx: dict[str, Any]) -> None:
    assert [entry["prefixed"] for entry in ctx["rest"]["predicates"]] == [
        "skos:prefLabel",
        "<https://example.org/zoo#eats>",
        "<https://example.org/zoo#lives>",
    ]
    assert all("count" not in entry for entry in ctx["rest"]["predicates"])


TYPES_QUERY = "SELECT ?t WHERE { ?s a ?t }"


@given("the vocabulary was asked")  # noqa: V103
def vocabulary_asked(ctx: dict[str, Any]) -> None:
    _ask(ctx)
    ctx["before"] = len(ctx["server"].requests)


@when("an agent runs a query on the endpoint")  # noqa: V103
def run_query(ctx: dict[str, Any]) -> None:
    params = {"name": "run_sparql", "arguments": {"query": TYPES_QUERY}}
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, _taxonomy(ctx)
    )
    assert reply is not None
    ctx["answer"] = json.loads(reply["result"]["content"][0]["text"])
    ctx.setdefault("before", 0)


@then("the endpoint received only that query")  # noqa: V103
def only_that_query(ctx: dict[str, Any]) -> None:
    assert [r["query"] for r in ctx["server"].requests][ctx["before"] :] == [
        TYPES_QUERY + " LIMIT 26"
    ]


@then("the answer writes the SKOS namespace as a prefix")  # noqa: V103
def short_skos(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["rows"][0][0] == "skos:Concept"

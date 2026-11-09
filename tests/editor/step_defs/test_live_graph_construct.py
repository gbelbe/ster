"""BDD step definitions for tests/features/viz/live_graph_construct.feature."""

from __future__ import annotations

import time
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import live_breaker, live_engine_errors, live_source, store
from ster import sparql_endpoint as ep
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from ster.sparql_query import run_query_on_taxonomy
from tests.support.fake_endpoint import FakeEndpoint
from tests.support.graph_of_query import graph_from_query
from tests.support.live_waits import short_live_waits

scenarios("../../features/viz/live_graph_construct.feature")

NS = "https://example.org/zoo#"
SUBCLASS = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
CLASS_TYPE = (
    "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://www.w3.org/2002/07/owl#Class>"
)
QUERY = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
SHORT_WAIT_S = 0.5
SLOW_ANSWER_S = 1.5


@pytest.fixture
def ctx(monkeypatch, tmp_path) -> Any:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    live_breaker.reset_breakers()
    live_engine_errors.reset_counts()
    state: dict[str, Any] = {"monkeypatch": monkeypatch}
    yield state
    live_engine_errors.reset_counts()
    live_breaker.reset_breakers()
    if "server" in state:
        state["server"].close()


def _classes(count: int, links: int) -> str:
    lines = [f"<{NS}K{i}> {CLASS_TYPE} ." for i in range(count)]
    lines += [f"<{NS}K{i + 1}> {SUBCLASS} <{NS}K{i}> ." for i in range(links)]
    return "\n".join(lines)


def _serve(ctx: dict[str, Any], reply) -> None:
    ctx["server"] = FakeEndpoint(reply, threaded=True)
    ctx["live"] = Taxonomy()
    attach_live_endpoint(ctx["live"], EndpointSource(ctx["server"].url))


def _turtle(body: str):
    return lambda _q: (200, "text/turtle", body.encode())


# ── givens ────────────────────────────────────────────────────────────────────


_LIVE_CLASSES = (
    "a live SPARQL endpoint that answers a CONSTRUCT with {c:d} classes and {n:d} subclass links"
)


@given(parsers.parse(_LIVE_CLASSES))  # noqa: V103
def live_classes(ctx: dict[str, Any], c: int, n: int) -> None:
    _serve(ctx, _turtle(_classes(c, n)))
    ctx["taxonomy"] = ctx["live"]


@given(parsers.parse("a local file with {c:d} classes and {n:d} subclass links"))  # noqa: V103
def local_classes(ctx: dict[str, Any], c: int, n: int) -> None:
    ctx["taxonomy"] = store.taxonomy_from_bytes(_as_turtle_file(c, n))


def _as_turtle_file(count: int, links: int) -> bytes:
    prefix = f"@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix ex: <{NS}> .\n"
    body = "".join(f"ex:K{i} a owl:Class .\n" for i in range(count))
    body += "".join(f"ex:K{i + 1} rdfs:subClassOf ex:K{i} .\n" for i in range(links))
    return (prefix + body).encode()


@given("the same data on a local file and behind a live SPARQL endpoint")  # noqa: V103
def same_data(ctx: dict[str, Any]) -> None:
    ctx["local"] = store.taxonomy_from_bytes(_as_turtle_file(3, 2))
    rows = run_query_on_taxonomy(ctx["local"], QUERY).rows
    _serve(ctx, _turtle("\n".join(f"{row[0]} ." for row in rows)))


@given("a live SPARQL endpoint that answers with more triples than the cap")  # noqa: V103
def over_the_cap(ctx: dict[str, Any]) -> None:
    _serve(ctx, _turtle(_classes(0, live_source.LIVE_ROW_CAP + 1)))
    ctx["taxonomy"] = ctx["live"]


@given("a live SPARQL endpoint that times out on every query")  # noqa: V103
def times_out(ctx: dict[str, Any]) -> None:
    short_live_waits(ctx["monkeypatch"], SHORT_WAIT_S)
    _serve(ctx, lambda _q: time.sleep(SLOW_ANSWER_S) or (200, "text/plain", b""))
    ctx["taxonomy"] = ctx["live"]


@given("a live SPARQL endpoint that fails with HTTP 500")  # noqa: V103
def fails_500(ctx: dict[str, Any]) -> None:
    _serve(ctx, lambda _q: (500, "text/plain", b"NOT YET IMPLEMENTED"))
    ctx["taxonomy"] = ctx["live"]


# ── whens ─────────────────────────────────────────────────────────────────────


@when("the graph view is asked for that CONSTRUCT")  # noqa: V103
@when("the graph view is asked for a CONSTRUCT")  # noqa: V103
def ask_graph(ctx: dict[str, Any]) -> None:
    ctx["graph"] = graph_from_query(ctx["taxonomy"], QUERY)


@when("the graph view is asked for the same CONSTRUCT on both")  # noqa: V103
def ask_both(ctx: dict[str, Any]) -> None:
    ctx["graph_live"] = graph_from_query(ctx["live"], QUERY)
    ctx["graph_local"] = graph_from_query(ctx["local"], QUERY)


# ── thens ─────────────────────────────────────────────────────────────────────


@then("the endpoint received the CONSTRUCT as written")  # noqa: V103
def received(ctx: dict[str, Any]) -> None:
    assert [r["query"] for r in ctx["server"].requests] == [QUERY]


@then(parsers.parse("the graph has {nodes:d} nodes and {edges:d} subclass edges"))  # noqa: V103
def shape(ctx: dict[str, Any], nodes: int, edges: int) -> None:
    graph = ctx["graph"]
    assert len(graph["nodes"]) == nodes
    assert len([e for e in graph["edges"] if e["type"] == "subClassOf"]) == edges


@then("both graphs are identical")  # noqa: V103
def identical(ctx: dict[str, Any]) -> None:
    def shape_of(graph: dict) -> tuple:
        return (
            sorted((n["id"], n["label"], n["type"]) for n in graph["nodes"]),
            sorted((e["source"], e["target"], e["type"]) for e in graph["edges"]),
        )

    assert "error" not in ctx["graph_live"]
    assert shape_of(ctx["graph_live"]) == shape_of(ctx["graph_local"])


@then("the graph holds the capped number of triples")  # noqa: V103
def capped(ctx: dict[str, Any]) -> None:
    assert len(ctx["graph"]["edges"]) == live_source.LIVE_ROW_CAP


@then("it says it was cut")  # noqa: V103
def says_cut(ctx: dict[str, Any]) -> None:
    assert ctx["graph"]["truncated"] is True


@then("it is not cut")  # noqa: V103
def not_cut(ctx: dict[str, Any]) -> None:
    assert not ctx["graph"].get("truncated")


@then("the graph payload carries the endpoint's timeout and no nodes")  # noqa: V103
def timeout_payload(ctx: dict[str, Any]) -> None:
    assert ctx["graph"]["nodes"] == []
    assert ctx["graph"]["code"] == "timeout"


@then("the graph payload's error says the engine failed")  # noqa: V103
def engine_failed(ctx: dict[str, Any]) -> None:
    assert "engine failed" in ctx["graph"]["error"]

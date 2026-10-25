"""BDD step definitions for tests/features/mcp/mcp_session_economy.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from rdflib.namespace import SKOS as SKOS_NAMESPACE

from ster import mcp_server as ms
from ster import store

scenarios("../../features/mcp/mcp_session_economy.feature")

NS = "https://example.org/zoo#"
SKOS = str(SKOS_NAMESPACE)
PREDICATES = "SELECT DISTINCT ?p WHERE { ?s ?p ?o }"
SKOS_PREFIX = f"PREFIX skos: <{SKOS}>\n"
SESSION = {"com.adeo/agent-session-id": "bdd-economy"}
BOUND_ZOO = f"""@prefix zoo: <{NS}> .
@prefix skos: <{SKOS}> .
zoo:Dog a skos:Concept ; skos:prefLabel "Dog"@en .
zoo:Doe a skos:Concept ; skos:prefLabel "Doe"@en .
"""


@pytest.fixture
def ctx() -> dict[str, Any]:
    ms._REMINDERS.clear()
    ms._SENT_PREFIXES.clear()
    yield {"meta": None}
    ms._REMINDERS.clear()
    ms._SENT_PREFIXES.clear()


def _call(ctx: dict[str, Any], tool: str, arguments: dict[str, Any]) -> dict:
    params: dict[str, Any] = {"name": tool, "arguments": arguments}
    if ctx["meta"]:
        params["_meta"] = ctx["meta"]
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, ctx["taxonomy"]
    )
    assert reply is not None
    ctx["text"] = reply["result"]["content"][0]["text"]
    ctx["answer"] = json.loads(ctx["text"])
    return ctx["answer"]


@given("a graph read from a file that binds the zoo prefix")  # noqa: V103
def bound_graph(ctx: dict[str, Any], tmp_path) -> None:
    path = tmp_path / "zoo.ttl"
    path.write_text(BOUND_ZOO, encoding="utf-8")
    ctx["taxonomy"] = store.load(path)


@given("an agent session")  # noqa: V103
def a_session(ctx: dict[str, Any]) -> None:
    ctx["meta"] = SESSION


@when("the agent lists the predicates in use twice")  # noqa: V103
def predicates_twice(ctx: dict[str, Any]) -> None:
    ctx["first"] = _call(ctx, "run_sparql", {"query": PREDICATES})
    ctx["second"] = _call(ctx, "run_sparql", {"query": PREDICATES})


@when(parsers.parse('the agent searches for "{word}" twice'))  # noqa: V103
def search_twice(ctx: dict[str, Any], word: str) -> None:
    ctx["first"] = _call(ctx, "search_entities", {"query": word})
    ctx["second"] = _call(ctx, "search_entities", {"query": word})


@when(parsers.parse('the agent runs a query with the misspelt predicate "{predicate}"'))  # noqa: V103
def misspelt(ctx: dict[str, Any], predicate: str) -> None:
    _call(ctx, "run_sparql", {"query": SKOS_PREFIX + f"SELECT ?s ?l WHERE {{ ?s {predicate} ?l }}"})


@when("the agent runs a query that finds concepts")  # noqa: V103
def finds_concepts(ctx: dict[str, Any]) -> None:
    _call(ctx, "run_sparql", {"query": SKOS_PREFIX + "SELECT ?s ?l WHERE { ?s skos:prefLabel ?l }"})


@when("the agent asks for the broader concept of a concept that exists")  # noqa: V103
def broader_of_existing(ctx: dict[str, Any]) -> None:
    query = SKOS_PREFIX + f"SELECT ?o WHERE {{ <{NS}C1> skos:broader ?o }}"
    _call(ctx, "run_sparql", {"query": query})


@when("the agent lists the tools")  # noqa: V103
def list_tools(ctx: dict[str, Any]) -> None:
    ctx["tools_json"] = json.dumps(ms.TOOLS, ensure_ascii=False, separators=(",", ":"))


@then("the first answer carries the prefix table")  # noqa: V103
@then("the first search carries the prefix table")  # noqa: V103
def first_has_table(ctx: dict[str, Any]) -> None:
    assert ctx["first"]["prefixes"]


@then("the second answer does not repeat it")  # noqa: V103
@then("the second search does not repeat it")  # noqa: V103
def second_has_no_table(ctx: dict[str, Any]) -> None:
    assert "prefixes" not in ctx["second"]


@then("the second answer carries it too")  # noqa: V103
def second_has_table(ctx: dict[str, Any]) -> None:
    assert ctx["second"]["prefixes"] == ctx["first"]["prefixes"]


@then("the hits have short URIs")  # noqa: V103
def short_hits(ctx: dict[str, Any]) -> None:
    assert sorted(hit["uri"] for hit in ctx["first"]["results"]) == ["zoo:Doe", "zoo:Dog"]


@then("the answer has no rows")  # noqa: V103
def no_rows(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["rows"] == []


@then("the answer has rows")  # noqa: V103
def has_rows(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["rows"]


@then(parsers.parse('it says "{term}" is unknown and suggests "{suggestion}"'))  # noqa: V103
def says_unknown(ctx: dict[str, Any], term: str, suggestion: str) -> None:
    assert ctx["answer"]["unknown_terms"] == [{"term": term, "did_you_mean": suggestion}]


@then("it says nothing about unknown names")  # noqa: V103
def says_nothing(ctx: dict[str, Any]) -> None:
    assert "unknown_terms" not in ctx["answer"]


@then(parsers.parse('only the predicate "{term}" is reported as unknown'))  # noqa: V103
def only_predicate(ctx: dict[str, Any], term: str) -> None:
    assert [entry["term"] for entry in ctx["answer"]["unknown_terms"]] == [term]


@then(parsers.parse("the list is under {limit:d} characters"))  # noqa: V103
def list_is_small(ctx: dict[str, Any], limit: int) -> None:
    assert len(ctx["tools_json"]) < limit

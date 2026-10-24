"""BDD step definitions for tests/features/mcp/live_discovery.feature."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import knowledge, live_search, live_vocabulary, schema_check
from ster import mcp_server as ms
from ster import sparql_endpoint as ep
from ster.live_source import LiveSource, attach_live_endpoint
from ster.model import Taxonomy
from ster.serve_target import EndpointTarget
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint
from tests.unit.test_knowledge_contract import TTL
from tests.unit.test_live_entity import LION as LION_ENTITY
from tests.unit.test_live_entity import _world as entity_world
from tests.unit.test_live_search import LION
from tests.unit.test_live_search import _world as search_world
from tests.unit.test_live_vocabulary import (
    ANIMAL,
    DOMAIN,
    KEEPER,
    KEPT_BY,
    META_TYPES,
    NS,
    OWL_NS,
    _zoo,
)

scenarios("../features/mcp/live_discovery.feature")

QUESTIONS = {
    "com.adeo/agent-session-question": "Which animals are kept?",
    "com.adeo/agent-question": "List the animals",
}
NEVER_ANSWERS_S = 2.0
CHECK_BOUND_S = 0.3
CHECK_PATIENCE_S = (
    1.5  # far under the endpoint's own wait, and over the check's bound with room for a slow run
)
ENVELOPE = {"mode", "complete", "not_read"}
ASK_ANSWER = (200, "application/sparql-results+json", b'{"head": {}, "boolean": true}')
SERVICE_DOWN = (503, "text/plain", b"no available server")


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> Any:
    live_vocabulary.forget_all()
    state: dict[str, Any] = {"servers": [], "monkeypatch": monkeypatch, "timeouts": []}
    yield state
    live_vocabulary.forget_all()
    for server in state["servers"]:
        server.close()


def _start(ctx: dict[str, Any], reply: Any) -> FakeEndpoint:
    server = FakeEndpoint(reply, threaded=True)
    ctx["servers"].append(server)
    ctx["server"] = server
    ctx["taxonomy"] = Taxonomy()
    attach_live_endpoint(ctx["taxonomy"], EndpointSource(server.url))
    return server


def _tool(ctx: dict[str, Any], name: str, **arguments: Any) -> dict[str, Any]:
    reply = ms.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments, "_meta": QUESTIONS},
        },
        ctx["taxonomy"],
    )
    assert reply is not None
    return json.loads(reply["result"]["content"][0]["text"])


def _queries(ctx: dict[str, Any]) -> list[str]:
    return [request["query"] for request in ctx["server"].requests]


# ── serving ────────────────────────────────────────────────────────────────


@given("an endpoint that answers a bare question")  # noqa: V103
def answers_bare(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint(ASK_ANSWER, threaded=True)
    ctx["servers"].append(ctx["server"])


@when("the reader serves it")  # noqa: V103
def serve(ctx: dict[str, Any]) -> None:
    EndpointTarget(EndpointSource(ctx["server"].url, live=True)).load()


@then("the only question the endpoint received was the check of the connection")  # noqa: V103
def only_the_check(ctx: dict[str, Any]) -> None:
    assert _queries(ctx) == ["ASK { ?s ?p ?o }"]


# ── the vocabulary ─────────────────────────────────────────────────────────


@given("an endpoint whose first types are owl:Class and rdf:Property, then Animal and Keeper")  # noqa: V103
def meta_first(ctx: dict[str, Any]) -> None:
    _start(ctx, _zoo(types=[META_TYPES[1], META_TYPES[0], ANIMAL, KEEPER]))


@given("an endpoint with an object property from Animal to Keeper")  # noqa: V103
def a_link(ctx: dict[str, Any]) -> None:
    _start(ctx, _zoo(types=[ANIMAL, KEEPER], links=[(KEPT_BY, ANIMAL, KEEPER)]))


@given("an endpoint that never answers the question about the object properties")  # noqa: V103
def links_fail(ctx: dict[str, Any]) -> None:
    _start(ctx, _zoo(types=[ANIMAL, KEEPER], failing=["rdfs:domain", DOMAIN]))


@when("an agent asks for the vocabulary of a live session")  # noqa: V103
def ask_vocabulary(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_vocabulary")


@then("Animal and Keeper come first, with an example subject each")  # noqa: V103
def animal_keeper_first(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["types"][:2] == ["ster_zoo:Animal", "ster_zoo:Keeper"]
    assert [name for name in ctx["answer"]["examples"] if "zoo" in name] == [
        "ster_zoo:Animal",
        "ster_zoo:Keeper",
    ]


@then("owl:Class and rdf:Property are not given an example")  # noqa: V103
def meta_without_example(ctx: dict[str, Any]) -> None:
    assert not {"owl:Class", "rdf:Property"} & set(ctx["answer"]["examples"])


@then("the vocabulary says that property goes from Animal to Keeper")  # noqa: V103
def link_told(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["links"] == [
        {"predicate": "ster_zoo:keptBy", "from": "ster_zoo:Animal", "to": "ster_zoo:Keeper"}
    ]


@then("no question was asked about the predicates of any instance")  # noqa: V103
def no_instance_probe(ctx: dict[str, Any]) -> None:
    assert not any("?p ?o" in query for query in _queries(ctx))


@then("the predicates are unknown, not empty")  # noqa: V103
def predicates_unknown(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["predicates"] is None


@then("the answer names the part that failed and the endpoint's own message")  # noqa: V103
def names_the_failure(ctx: dict[str, Any]) -> None:
    [missing] = [
        part for part in ctx["answer"]["not_read"] if part["part"] == "the object properties"
    ]
    assert "cannot unfold" in missing["reason"]


# ── the overview ───────────────────────────────────────────────────────────


@given("a live session whose classes could not be read")  # noqa: V103
def classes_fail(ctx: dict[str, Any]) -> None:
    _start(ctx, _zoo(types=[ANIMAL, KEEPER], failing=[f"?c a <{OWL_NS}Class>"]))


@when("an agent asks for the overview")  # noqa: V103
def ask_overview(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_overview")


@then("the number of classes is unknown, not zero")  # noqa: V103
def classes_unknown(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["counts"]["classes"] is None


@then("it is listed among what was not measured")  # noqa: V103
def listed_unmeasured(ctx: dict[str, Any]) -> None:
    assert "counts.classes" in ctx["answer"]["not_measured"]


# ── the search ─────────────────────────────────────────────────────────────


@given("a live session on an endpoint declaring the class Animal")  # noqa: V103
def declares_animal(ctx: dict[str, Any]) -> None:
    _start(ctx, search_world())


@given('a live session and an endpoint holding an Animal labelled "Leo the Lion"')  # noqa: V103
def holds_a_lion(ctx: dict[str, Any]) -> None:
    _start(ctx, search_world())
    real = ep.query

    def spy(source: Any, text: str, timeout: float) -> Any:
        if "CONTAINS(LCASE" in text:
            ctx["timeouts"].append(timeout)
        return real(source, text, timeout)

    ctx["monkeypatch"].setattr(ep, "query", spy)


@given("a live session whose search among the instances fails")  # noqa: V103
def instances_fail(ctx: dict[str, Any]) -> None:
    _start(ctx, search_world(instance_failure=True))


@when('an agent searches for "anim"')  # noqa: V103
def search_anim(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "search_entities", query="anim")


@when('an agent searches for "lion" among the instances of Animal')  # noqa: V103
def search_within(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "search_entities", query="lion", within=ANIMAL)


@when("an agent searches for a name")  # noqa: V103
def search_name(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "search_entities", query="lion")


@then("Animal is found with its address")  # noqa: V103
def animal_found(ctx: dict[str, Any]) -> None:
    assert [hit["uri"] for hit in ctx["answer"]["results"]] == ["ster_zoo:Animal"]


@then("the answer says the declared names were searched")  # noqa: V103
def says_declared(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["searched"] == [live_search.SEARCHED_DECLARED]


@then("no question about instances reached the endpoint")  # noqa: V103
def no_instance_question(ctx: dict[str, Any]) -> None:
    assert not any("CONTAINS(LCASE" in query for query in _queries(ctx))


@then("the animal is found with its address")  # noqa: V103
def lion_found(ctx: dict[str, Any]) -> None:
    assert [hit["uri"] for hit in ctx["answer"]["results"]] == [LION]


@then("the question carried a limit and a short timeout")  # noqa: V103
def bounded_question(ctx: dict[str, Any]) -> None:
    [query] = [q for q in _queries(ctx) if "CONTAINS(LCASE" in q]
    assert " LIMIT " in query
    assert ctx["timeouts"] == [live_search.SEARCH_TIMEOUT_S]


@then("the answer says what was searched and that the search did not finish")  # noqa: V103
def says_unfinished(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["searched"]
    assert ctx["answer"]["complete"] is False
    assert ctx["answer"]["not_read"]


@then("it does not return an empty list as if the name were absent")  # noqa: V103
def not_an_absence(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["results"] == []
    assert "cannot unfold" in ctx["answer"]["not_read"][0]["reason"]


# ── the entity ─────────────────────────────────────────────────────────────


@given('a live session and an endpoint holding the animal "Leo"')  # noqa: V103
def holds_leo(ctx: dict[str, Any]) -> None:
    _start(ctx, entity_world())


@given("a live session whose endpoint answers 503 to every question about an entity")  # noqa: V103
def entity_down(ctx: dict[str, Any]) -> None:
    _start(ctx, entity_world(failure=(503, b"no available server")))


@when("an agent asks for the entity of that animal")  # noqa: V103
def ask_leo(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_entity", uri=LION_ENTITY)


@when("an agent asks for an entity nobody declared")  # noqa: V103
def ask_nobody(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_entity", uri=f"{NS}nobody")


@then("the sheet comes from the endpoint, with every property it holds")  # noqa: V103
def sheet_from_endpoint(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["source"] == "endpoint"
    assert ctx["answer"]["properties"]["ster_zoo:weight"] == ["190", "191"]


@then("the answer is the endpoint's failure with its own message, not an unknown address")  # noqa: V103
def failure_not_unknown(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "endpoint_error"
    assert "no available server" in ctx["answer"]["message"]


# ── the names of a query ───────────────────────────────────────────────────


@given("a live session whose declared names were read")  # noqa: V103
def names_read(ctx: dict[str, Any]) -> None:
    _start(ctx, search_world())
    _tool(ctx, "get_vocabulary")


@when('an agent runs a query naming "Animl"')  # noqa: V103
def run_misspelt(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(
        ctx, "run_sparql", query=f"SELECT ?s WHERE {{ ?s a <{NS}Animl> }} LIMIT 5"
    )


@when("an agent runs a query naming a class")  # noqa: V103
def run_naming_a_class(ctx: dict[str, Any]) -> None:
    _tool(ctx, "get_vocabulary")
    ctx["answer"] = _tool(
        ctx, "run_sparql", query=f"SELECT ?s WHERE {{ ?s a <{NS}Componnt> }} LIMIT 5"
    )


@then("the answer carries the rows the endpoint gave")  # noqa: V103
def carries_rows(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["rows"]


@then('it names "Animl" as unknown, with Animal as the closest declared name')  # noqa: V103
def names_animl(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["unknown_terms"] == [
        {"term": f"<{NS}Animl>", "did_you_mean": "ster_zoo:Animal"}
    ]


@then("the class is not reported as unknown")  # noqa: V103
def not_unknown(ctx: dict[str, Any]) -> None:
    assert "unknown_terms" not in ctx["answer"]


@then("the answer says the name could not be compared")  # noqa: V103
def could_not_compare(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["unchecked_terms"] == [f"<{NS}Componnt>"]


# ── bounds and failures ────────────────────────────────────────────────────


@given("an endpoint that never answers")  # noqa: V103
def never_answers(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint(
        lambda _q: time.sleep(NEVER_ANSWERS_S) or (200, "text/plain", b""), threaded=True
    )
    ctx["servers"].append(ctx["server"])
    ctx["monkeypatch"].setattr(schema_check, "CHECK_TIMEOUT_S", CHECK_BOUND_S)


@when("the terms of an empty answer are checked")  # noqa: V103
def check_terms(ctx: dict[str, Any]) -> None:
    source = LiveSource(EndpointSource(ctx["server"].url))
    started = time.monotonic()
    ctx["check"] = schema_check.check_terms(
        source, f"SELECT ?s WHERE {{ ?s a <{NS}Animal> }}", {}, []
    )
    ctx["took"] = time.monotonic() - started


@then("the check ends within its own short bound, not within the endpoint's long one")  # noqa: V103
def ends_within_bound(ctx: dict[str, Any]) -> None:
    assert ctx["took"] < CHECK_PATIENCE_S


@then("the term is reported as unchecked, not as known")  # noqa: V103
def reported_unchecked(ctx: dict[str, Any]) -> None:
    assert ctx["check"].unchecked == [f"<{NS}Animal>"]
    assert ctx["check"].unknown == []


@given("an endpoint that answers 503 with a message")  # noqa: V103
def answers_503(ctx: dict[str, Any]) -> None:
    _start(ctx, SERVICE_DOWN)


@when("an agent runs a query")  # noqa: V103
def run_a_query(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "run_sparql", query="SELECT ?s WHERE { ?s ?p ?o } LIMIT 3")


@then("the answer carries the status and the endpoint's own message")  # noqa: V103
def carries_status(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "query_error"
    assert "503" in ctx["answer"]["message"]
    assert "no available server" in ctx["answer"]["message"]


# ── the tools list ─────────────────────────────────────────────────────────


@given("a live session")  # noqa: V103
def a_live_session(ctx: dict[str, Any]) -> None:
    _start(ctx, _zoo())


@when("an agent lists the tools")  # noqa: V103
def list_tools(ctx: dict[str, Any]) -> None:
    reply = ms.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, ctx["taxonomy"])
    assert reply is not None
    ctx["tools"] = {tool["name"]: tool["description"] for tool in reply["result"]["tools"]}


@then("run_sparql is described as an endpoint query with its own time limit")  # noqa: V103
def description_speaks_of_endpoint(ctx: dict[str, Any]) -> None:
    description = ctx["tools"]["run_sparql"]
    assert "endpoint" in description
    assert "60 seconds" in description
    assert "open file" not in description
    assert "10 seconds" not in description


# ── one voice for both modes ───────────────────────────────────────────────


@given("the same small ontology held in a file and at an endpoint")  # noqa: V103
def same_ontology(ctx: dict[str, Any], tmp_path: Path) -> None:
    from ster.store import load  # noqa: PLC0415

    path = tmp_path / "zoo.ttl"
    path.write_text(TTL)
    ctx["file"] = knowledge.knowledge_of(load(path))
    _start(ctx, _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER]))
    ctx["live"] = knowledge.knowledge_of(ctx["taxonomy"])


@when("an agent asks both for the overview, the vocabulary, a search and an entity")  # noqa: V103
def ask_both(ctx: dict[str, Any]) -> None:
    ctx["answers"] = [
        [
            each.overview("en"),
            each.vocabulary(),
            each.search("anim", 5, "en", None).as_dict(),
            each.entity(ANIMAL, "en"),
        ]
        for each in (ctx["file"], ctx["live"])
    ]


@then("both answers carry the mode, whether they are complete and what was not read")  # noqa: V103
def both_carry_envelope(ctx: dict[str, Any]) -> None:
    for answers in ctx["answers"]:
        assert all(set(answer) >= ENVELOPE for answer in answers)
    assert {a["mode"] for a in ctx["answers"][0]} == {"file"}
    assert {a["mode"] for a in ctx["answers"][1]} == {"live"}

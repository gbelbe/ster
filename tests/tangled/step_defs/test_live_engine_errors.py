"""BDD step definitions for tests/features/mcp/live_engine_errors.feature."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import live_breaker, live_engine_errors
from ster import sparql_endpoint as ep
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.mcp_calls import call_tool

scenarios("../../features/mcp/live_engine_errors.feature")

ANSWERED_ON_QUERY = 2
QUERY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"
ANSWER = paged_reply(["s"], [["https://example.org/zoo#A"]])
ENGINE_MESSAGE = "NOT YET IMPLEMENTED"
ENGINE_FAILED = "engine failed"
NOT_SYNTAX = "not a mistake in your SPARQL syntax"
STRUCTURE = "one pattern per query"
TYPE_HINT = "a <Type>"


@pytest.fixture
def ctx(monkeypatch, tmp_path) -> Any:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    live_breaker.reset_breakers()
    live_engine_errors.reset_counts()
    state: dict[str, Any] = {"answers": []}
    yield state
    live_engine_errors.reset_counts()
    live_breaker.reset_breakers()
    if "server" in state:
        state["server"].close()


def _start(ctx: dict[str, Any], reply) -> None:
    ctx["server"] = FakeEndpoint(reply, threaded=True)
    ctx["taxonomy"] = Taxonomy()
    attach_live_endpoint(ctx["taxonomy"], EndpointSource(ctx["server"].url))


def _run(ctx: dict[str, Any], count: int = 1) -> None:
    for _ in range(count):
        ctx["answers"].append(call_tool(ctx["taxonomy"], "run_sparql", query=QUERY))


def _message(answer: dict[str, Any]) -> str:
    return answer.get("message", "")


# ── givens ────────────────────────────────────────────────────────────────────


@given("a live SPARQL endpoint that answers every query")  # noqa: V103
def healthy(ctx: dict[str, Any]) -> None:
    _start(ctx, ANSWER)


@given("a live SPARQL endpoint that fails with HTTP 500")  # noqa: V103
def fails_500(ctx: dict[str, Any]) -> None:
    _start(ctx, (500, "text/plain", ENGINE_MESSAGE.encode()))


@given("a live SPARQL endpoint that fails, answers, then fails again")  # noqa: V103
def fails_answers_fails(ctx: dict[str, Any]) -> None:
    seen: list[str] = []

    def reply(query: str):
        seen.append(query)
        if len(seen) == ANSWERED_ON_QUERY:
            return ANSWER(query)
        return 500, "text/plain", ENGINE_MESSAGE.encode()

    _start(ctx, reply)


@given("a live SPARQL endpoint that refuses a query with HTTP 400")  # noqa: V103
def refuses_400(ctx: dict[str, Any]) -> None:
    _start(ctx, (400, "text/plain", b"Parse error at line 1"))


# ── whens ─────────────────────────────────────────────────────────────────────


@when("an agent runs a query")  # noqa: V103
def run_one(ctx: dict[str, Any]) -> None:
    _run(ctx)


@when(parsers.parse("an agent runs {count:d} queries"))  # noqa: V103
def run_queries(ctx: dict[str, Any], count: int) -> None:
    _run(ctx, count)


# ── thens ─────────────────────────────────────────────────────────────────────


@then("no answer carries an engine note")  # noqa: V103
def no_note(ctx: dict[str, Any]) -> None:
    assert all(ENGINE_FAILED not in _message(a) for a in ctx["answers"])


@then("the answer carries no engine note")  # noqa: V103
def answer_no_note(ctx: dict[str, Any]) -> None:
    assert ENGINE_FAILED not in _message(ctx["answers"][-1])


@then("the answer keeps the endpoint's message")  # noqa: V103
def keeps_message(ctx: dict[str, Any]) -> None:
    assert ENGINE_MESSAGE in _message(ctx["answers"][0])


@then("it adds that the endpoint's engine failed, not the query's syntax")  # noqa: V103
def first_note(ctx: dict[str, Any]) -> None:
    message = _message(ctx["answers"][0])
    assert ENGINE_FAILED in message
    assert NOT_SYNTAX in message


@then("the second answer suggests one pattern per query and dropping the type constraint")  # noqa: V103
def second_note(ctx: dict[str, Any]) -> None:
    message = _message(ctx["answers"][1])
    assert STRUCTURE in message
    assert TYPE_HINT in message


@then(parsers.parse("all {count:d} were sent to the endpoint"))  # noqa: V103
def all_sent(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["server"].requests) == count


@then("the third answer carries only the first note")  # noqa: V103
def third_first_note_only(ctx: dict[str, Any]) -> None:
    message = _message(ctx["answers"][2])
    assert NOT_SYNTAX in message
    assert STRUCTURE not in message

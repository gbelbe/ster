"""BDD step definitions for tests/features/mcp/live_patience.feature."""

from __future__ import annotations

import threading
import time
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import live_breaker, live_watch
from ster import sparql_endpoint as ep
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.live_waits import short_live_waits
from tests.support.mcp_calls import call_tool

scenarios("../../features/mcp/live_patience.feature")

HEAVY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"
TEST_QUESTION = "ASK {}"
HEALTHY_CANARY_WAIT_S = 5.0
WAIT_S = 0.4
HEAVY_TAKES_S = 0.9
NEVER_S = 30.0
CEILING_S = 1.2
SLOW_S = 0.3
ANSWER = paged_reply(["s"], [["https://example.org/zoo#A"]])
ASK_ANSWER = (200, "application/sparql-results+json", b'{"head": {}, "boolean": true}')
SERVER = "server"
ANSWERS, PATCHER, TAXONOMY, ERROR = "answers", "monkeypatch", "taxonomy", "error"  # keys and fields
CEILING_NAME = "CEILING_S"


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict[str, Any]:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    live_breaker.reset_breakers()
    short_live_waits(monkeypatch, WAIT_S)
    state: dict[str, Any] = {ANSWERS: [], PATCHER: monkeypatch}
    yield state
    live_breaker.reset_breakers()
    if SERVER in state:
        state[SERVER].close()


def _serve(ctx: dict[str, Any], reply) -> None:
    ctx[SERVER] = FakeEndpoint(reply, threaded=True)
    ctx[TAXONOMY] = Taxonomy()
    attach_live_endpoint(ctx[TAXONOMY], EndpointSource(ctx[SERVER].url))


def _heavy_takes(seconds: float):
    def reply(query: str):
        if query == TEST_QUESTION:
            return ASK_ANSWER
        time.sleep(seconds)
        return ANSWER(query)

    return reply


def _healthy_canary(ctx: dict[str, Any]) -> None:
    """An endpoint that answers must not look silent because the machine running the test is busy."""
    ctx[PATCHER].setattr(live_watch, "CANARY_WAIT_S", HEALTHY_CANARY_WAIT_S)


def _asked_trivial(ctx: dict[str, Any]) -> int:
    return sum(1 for r in ctx[SERVER].requests if r["query"] == TEST_QUESTION)


@given("a live SPARQL endpoint that answers a heavy query late and every other question at once")  # noqa: V103
def heavy_but_healthy(ctx):
    _healthy_canary(ctx)
    ctx[PATCHER].setattr(live_watch, CEILING_NAME, CEILING_S * 2)
    _serve(ctx, _heavy_takes(HEAVY_TAKES_S))


@given("a live SPARQL endpoint that never finishes a heavy query but answers every other question")  # noqa: V103
def never_finishes(ctx):
    _healthy_canary(ctx)
    ctx[PATCHER].setattr(live_watch, CEILING_NAME, CEILING_S)
    _serve(ctx, _heavy_takes(NEVER_S))


@given("a live SPARQL endpoint that answers nothing in time")  # noqa: V103
def answers_nothing(ctx):
    _serve(ctx, lambda query: time.sleep(NEVER_S) or ANSWER(query))


@given("a live SPARQL endpoint that answers slowly")  # noqa: V103
def answers_slowly(ctx):
    _healthy_canary(ctx)
    ctx[PATCHER].setattr(live_breaker, "SLOW_ANSWER_S", SLOW_S / 2)
    ctx[PATCHER].setattr(live_watch, CEILING_NAME, CEILING_S * 2)
    _serve(ctx, _heavy_takes(SLOW_S))


@when("an agent runs the heavy query")  # noqa: V103
def run_heavy(ctx):
    ctx[ANSWERS].append(call_tool(ctx[TAXONOMY], "run_sparql", query=HEAVY))


@when(parsers.parse("an agent runs the heavy query {count:d} times"))  # noqa: V103
def run_heavy_times(ctx, count):
    for _ in range(count):
        run_heavy(ctx)


@when("two more queries are sent at the same moment")  # noqa: V103
def two_at_once(ctx):
    got: list[dict[str, Any]] = []
    gate = threading.Barrier(2)

    def send():
        gate.wait()
        got.append(call_tool(ctx[TAXONOMY], "run_sparql", query=HEAVY))

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ctx["together"] = got


@then("the query is answered with its rows")  # noqa: V103
def answered(ctx):
    assert ctx[ANSWERS][-1]["rows"]
    assert ERROR not in ctx[ANSWERS][-1]


@then("the endpoint was asked a trivial question while the query ran")  # noqa: V103
def canary_asked(ctx):
    assert _asked_trivial(ctx) >= 1


@then("each answer says the query is too heavy for this graph")  # noqa: V103
def too_heavy(ctx):
    for answer in ctx[ANSWERS]:
        assert "too heavy for this graph" in answer["message"]


@then("no answer says the endpoint is overloaded")  # noqa: V103
def never_overloaded(ctx):
    assert all(a[ERROR] != "endpoint_overloaded" for a in ctx[ANSWERS])


@then("the answer says the endpoint is saturated and not to retry")  # noqa: V103
def saturated(ctx):
    message = ctx[ANSWERS][-1]["message"]
    assert "is saturated" in message
    assert "Do not retry now" in message


@then("it is reported as a timeout")  # noqa: V103
def timeout_code(ctx):
    assert ctx[ANSWERS][-1]["error"] == "timeout"


@then("one of them is answered and the other is refused to protect the endpoint")  # noqa: V103
def one_refused(ctx):
    errors = sorted(a.get(ERROR, "") for a in ctx["together"])
    assert errors == ["", "endpoint_overloaded"]

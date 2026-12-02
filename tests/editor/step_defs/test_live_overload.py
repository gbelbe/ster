"""BDD step definitions for tests/features/mcp/live_overload.feature."""

from __future__ import annotations

import json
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

scenarios("../../features/mcp/live_overload.feature")

QUERY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"
TEST_QUESTION = "ASK {}"  # what ster asks an endpoint to see whether it copes
WAIT_FOR_S = 5.0
POLL_S = 0.02
HEALTHY_CANARY_WAIT_S = (
    5.0  # an endpoint that answers must not look silent because the machine is busy
)
SHORT_WAIT_S = 0.5
SLOW_ANSWER_S = 1.5
# One timeout between answers: two in a row open the breaker, so the answers must not look late on a busy machine.
# The wait is long against an answer and the silence longer than the wait.
ONCE_WAIT_S = 2.0
ONCE_SILENCE_S = 3.0
COOLDOWN_S = 60.0
ANSWER = paged_reply(["s"], [["https://example.org/zoo#A"]])


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def ctx(monkeypatch, tmp_path) -> Any:
    clock = _Clock()
    monkeypatch.setattr(live_breaker, "_now", clock)
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    live_breaker.reset_breakers()
    state: dict[str, Any] = {"clock": clock, "answers": [], "monkeypatch": monkeypatch}
    yield state
    live_breaker.reset_breakers()
    if "server" in state:
        state["server"].close()


def _start(
    ctx: dict[str, Any], reply, *, times_out: bool = False, wait_s: float = SHORT_WAIT_S
) -> None:
    if times_out:  # only an endpoint that is meant to time out gets a short wait, so load cannot trip the others
        short_live_waits(ctx["monkeypatch"], wait_s)
    ctx["server"] = FakeEndpoint(reply, threaded=True)
    ctx["taxonomy"] = Taxonomy()
    attach_live_endpoint(ctx["taxonomy"], EndpointSource(ctx["server"].url))


def _asked(ctx: dict[str, Any]) -> list[dict]:
    """What was asked on the agent's behalf; ster's own test questions to the endpoint are not counted."""
    return [r for r in ctx["server"].requests if r["query"] != TEST_QUESTION]


def _wait_for_asked(ctx: dict[str, Any], count: int) -> int:
    """How many of the agent's queries reached the endpoint, once at least *count* have (or after a few seconds)."""
    deadline = time.monotonic() + WAIT_FOR_S
    while len(_asked(ctx)) < count and time.monotonic() < deadline:
        time.sleep(POLL_S)
    return len(_asked(ctx))


def _silent_for(seconds: float):
    def silent(_query):
        time.sleep(seconds)
        return 200, "text/plain", b""

    return silent


_silent = _silent_for(SLOW_ANSWER_S)


def _run(ctx: dict[str, Any], count: int = 1) -> None:
    for _ in range(count):
        ctx["answers"].append(call_tool(ctx["taxonomy"], "run_sparql", query=QUERY))


# ── givens ────────────────────────────────────────────────────────────────────


@given("a live SPARQL endpoint that answers every query")  # noqa: V103
def healthy(ctx: dict[str, Any]) -> None:
    _start(ctx, ANSWER)


@given("a live SPARQL endpoint that times out once and then answers")  # noqa: V103
def times_out_once(ctx: dict[str, Any]) -> None:
    seen: list[str] = []

    def reply(query: str):
        seen.append(query)
        return _silent_for(ONCE_SILENCE_S)(query) if len(seen) == 1 else ANSWER(query)

    _start(ctx, reply, times_out=True, wait_s=ONCE_WAIT_S)


@given("a live SPARQL endpoint that times out on every query")  # noqa: V103
def always_times_out(ctx: dict[str, Any]) -> None:
    _start(ctx, _silent, times_out=True)


@given("a live SPARQL endpoint that has just been given up on")  # noqa: V103
def given_up_on(ctx: dict[str, Any]) -> None:
    _start(ctx, _silent, times_out=True)
    _run(ctx, 2)
    ctx["answers"].clear()
    ctx["sent_when_open"] = _wait_for_asked(ctx, 2)  # the two that timed out


@given("overload protection is switched off in the settings")  # noqa: V103
def switched_off(ctx: dict[str, Any]) -> None:
    ep._CONFIG_FILE.write_text(json.dumps({"overload_after": 0}))


# ── whens ─────────────────────────────────────────────────────────────────────


@when(parsers.parse("an agent runs {count:d} queries"))  # noqa: V103
def run_queries(ctx: dict[str, Any], count: int) -> None:
    _run(ctx, count)


@when("the cool-down has passed and the endpoint answers")  # noqa: V103
def cooled_and_answers(ctx: dict[str, Any]) -> None:
    ctx["monkeypatch"].setattr(
        live_watch, "CANARY_WAIT_S", HEALTHY_CANARY_WAIT_S
    )  # a busy test machine
    ctx["server"].reply = ANSWER
    ctx["clock"].now += COOLDOWN_S
    _run(ctx)


@when("the cool-down has passed and the endpoint still times out")  # noqa: V103
def cooled_and_still_silent(ctx: dict[str, Any]) -> None:
    ctx["clock"].now += COOLDOWN_S
    _run(ctx)  # the probe, which times out
    ctx["sent_after_probe"] = len(
        _asked(ctx)
    )  # the test question timed out: none of the agent's went


# ── thens ─────────────────────────────────────────────────────────────────────


@then("every query was sent to the endpoint")  # noqa: V103
def all_sent(ctx: dict[str, Any]) -> None:
    assert _wait_for_asked(ctx, len(ctx["answers"])) == len(ctx["answers"])


@then("none was refused as overloaded")  # noqa: V103
def none_refused(ctx: dict[str, Any]) -> None:
    assert all(a.get("error") != "endpoint_overloaded" for a in ctx["answers"])


@then(parsers.parse("all {count:d} were sent to the endpoint"))  # noqa: V103
def n_sent(ctx: dict[str, Any], count: int) -> None:
    assert _wait_for_asked(ctx, count) == count


@then(parsers.parse("only {count:d} were sent to the endpoint"))  # noqa: V103
def only_n_sent(ctx: dict[str, Any], count: int) -> None:
    assert _wait_for_asked(ctx, count) == count


@then("the third answer says the endpoint is overloaded and not to retry")  # noqa: V103
def third_refused(ctx: dict[str, Any]) -> None:
    third = ctx["answers"][2]
    assert third["error"] == "endpoint_overloaded"
    assert "do not retry" in third["message"].lower()


@then("the next query is answered normally")  # noqa: V103
def answered_normally(ctx: dict[str, Any]) -> None:
    assert "error" not in ctx["answers"][-1]
    assert ctx["answers"][-1]["rows"]


@then("the queries after it are sent to the endpoint as usual")  # noqa: V103
def later_sent(ctx: dict[str, Any]) -> None:
    before = len(_asked(ctx))
    _run(ctx, 3)
    assert _wait_for_asked(ctx, before + 3) == before + 3


@then("the next query is refused again without being sent")  # noqa: V103
def refused_again(ctx: dict[str, Any]) -> None:
    _run(ctx)
    assert ctx["answers"][-1]["error"] == "endpoint_overloaded"
    assert len(_asked(ctx)) == ctx["sent_after_probe"]

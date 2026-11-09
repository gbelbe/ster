"""BDD step definitions for tests/features/mcp/live_endpoint.feature."""

from __future__ import annotations

import json
import re
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster import live_source
from ster import mcp_server as ms
from ster.api import SSEBroadcaster, create_app
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.live_waits import short_live_waits

scenarios("../../features/mcp/live_endpoint.feature")

COLUMNS = ["s"]
LISTING = "SELECT ?s WHERE { ?s ?p ?o } ORDER BY ?s"
FIRST_PAGE = 25
TOKEN = "t"
LOCAL = {"Authorization": f"Bearer {TOKEN}", "Origin": "https://localhost:8000"}
SHORT_TIMEOUT_S = 0.3
SLOW_ANSWER_S = 1.5
SHORT_WAIT_S = 0.3
SHORTER_THAN_THE_WAIT_S = 0.1  # the agent-side default, far below what a live query is given
SMALL_CAP = 40


@pytest.fixture
def ctx(monkeypatch) -> Any:
    state: dict[str, Any] = {"login": {}, "reply": None}
    ms._REMINDERS.clear()
    yield state
    ms._REMINDERS.clear()
    if "server" in state:
        state["server"].close()


def _server(ctx: dict[str, Any]) -> FakeEndpoint:
    if "server" not in ctx:
        rows = [[f"https://example.org/zoo#E{i}"] for i in range(ctx["rows"])]
        ctx["server"] = FakeEndpoint(ctx["reply"] or paged_reply(COLUMNS, rows))
    return ctx["server"]


def _taxonomy(ctx: dict[str, Any]) -> Taxonomy:
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(_server(ctx).url, **ctx["login"]))
    return taxonomy


def _sparql(ctx: dict[str, Any], query: str, **arguments: Any) -> dict:
    params = {"name": "run_sparql", "arguments": {"query": query, **arguments}}
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, _taxonomy(ctx)
    )
    assert reply is not None
    ctx["answer"] = json.loads(reply["result"]["content"][0]["text"])
    ctx.setdefault("answers", []).append(ctx["answer"])
    return ctx["answer"]


def _rest(ctx: dict[str, Any], **body: Any) -> dict:
    app = create_app(_taxonomy(ctx), TOKEN, SSEBroadcaster(), lambda _t: None)
    response = TestClient(app).post(
        "/api/sparql_query", json={"query": LISTING, **body}, headers=LOCAL
    )
    ctx["rest"] = response.json()
    return ctx["rest"]


def _limits(ctx: dict[str, Any]) -> list[int]:
    return [
        int(m.group(1))
        for r in ctx["server"].requests
        if (m := re.search(r"LIMIT (\d+)", r["query"]))
    ]


# ── givens ────────────────────────────────────────────────────────────────────


@given(parsers.parse("a live SPARQL endpoint holding {count:d} rows"))  # noqa: V103
def endpoint(ctx: dict[str, Any], count: int) -> None:
    ctx["rows"] = count


@given("the endpoint wants a login")  # noqa: V103
def wants_login(ctx: dict[str, Any]) -> None:
    ctx["login"] = {"login": "alice", "password": "s3cret"}


@given("the endpoint answers with an error")  # noqa: V103
def answers_error(ctx: dict[str, Any]) -> None:
    ctx["reply"] = (400, "text/plain", b"Parse error at line 1")


@given("the endpoint does not answer in time")  # noqa: V103
def too_slow(ctx: dict[str, Any], monkeypatch) -> None:
    ctx["reply"] = lambda _query: time.sleep(SLOW_ANSWER_S) or (200, "text/plain", b"")
    short_live_waits(monkeypatch, SHORT_TIMEOUT_S)


@given("the endpoint answers after a short wait")  # noqa: V103
def short_wait(ctx: dict[str, Any], monkeypatch) -> None:
    answer = paged_reply(COLUMNS, [[f"https://example.org/zoo#E{i}"] for i in range(ctx["rows"])])
    ctx["reply"] = lambda query: time.sleep(SHORT_WAIT_S) or answer(query)
    monkeypatch.setattr(ms.ctx, "SPARQL_TIMEOUT_S", SHORTER_THAN_THE_WAIT_S)


# ── whens ─────────────────────────────────────────────────────────────────────


@when("an agent runs a listing query")  # noqa: V103
def listing(ctx: dict[str, Any]) -> None:
    _sparql(ctx, LISTING, limit=FIRST_PAGE)


@when("an agent runs a listing query and then reads on with the offset it was given")  # noqa: V103
def listing_then_next(ctx: dict[str, Any]) -> None:
    first = _sparql(ctx, LISTING, limit=FIRST_PAGE)
    _sparql(ctx, LISTING, limit=FIRST_PAGE, offset=first["next_offset"])


@when("an agent runs a listing query that ends with LIMIT 10")  # noqa: V103
def own_limit(ctx: dict[str, Any]) -> None:
    _sparql(ctx, LISTING + " LIMIT 10", limit=FIRST_PAGE)


@when("an agent reads the second page of a listing query that ends with LIMIT 30")  # noqa: V103
def own_limit_second_page(ctx: dict[str, Any]) -> None:
    _sparql(ctx, LISTING + " LIMIT 30", limit=FIRST_PAGE, offset=FIRST_PAGE)


@when("an agent asks whether anything exists")  # noqa: V103
def ask(ctx: dict[str, Any]) -> None:
    _sparql(ctx, "ASK { ?s ?p ?o }")


@when("an agent sends an INSERT")  # noqa: V103
def insert(ctx: dict[str, Any]) -> None:
    _sparql(ctx, "INSERT DATA { <https://example.org/a> <https://example.org/b> 1 }")


@when(parsers.parse("a page asks the REST API for {limit:d} rows of the listing"))  # noqa: V103
def rest_limited(ctx: dict[str, Any], limit: int) -> None:
    _rest(ctx, limit=limit)


@when("a page asks the REST API for the listing with no limit")  # noqa: V103
def rest_unlimited(ctx: dict[str, Any], monkeypatch) -> None:
    monkeypatch.setattr(live_source, "LIVE_ROW_CAP", SMALL_CAP)
    _rest(ctx)


# ── thens ─────────────────────────────────────────────────────────────────────


@then(parsers.parse("the endpoint was asked for {count:d} rows, not {whole:d}"))  # noqa: V103
def asked_for(ctx: dict[str, Any], count: int, whole: int) -> None:
    assert _limits(ctx) == [count]
    assert count < whole


@then(parsers.parse("the endpoint was asked for {count:d} rows at most"))  # noqa: V103
def asked_at_most(ctx: dict[str, Any], count: int) -> None:
    assert max(_limits(ctx)) <= count


@then("the endpoint was asked for one row more than the safety cap")  # noqa: V103
def asked_cap(ctx: dict[str, Any]) -> None:
    assert _limits(ctx) == [SMALL_CAP + 1]


@then(parsers.parse("the answer holds {count:d} rows"))  # noqa: V103
def holds(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["answer"]["rows"]) == count


@then(parsers.parse("the REST answer holds {count:d} rows"))  # noqa: V103
def rest_holds(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["rest"]["rows"]) == count


@then("the answer says more rows exist, without a total")  # noqa: V103
def more_without_total(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["truncated"] is True
    assert ctx["answer"]["next_offset"] == FIRST_PAGE
    assert "row_count" not in ctx["answer"]


@then("the answer says nothing more exists")  # noqa: V103
def nothing_more(ctx: dict[str, Any]) -> None:
    assert "truncated" not in ctx["answer"]


@then(parsers.parse("the second request carries an offset of {offset:d}"))  # noqa: V103
def second_offset(ctx: dict[str, Any], offset: int) -> None:
    assert f"OFFSET {offset}" in ctx["server"].requests[1]["query"]


@then(parsers.parse("the second answer starts at row {row:d}"))  # noqa: V103
def second_starts(ctx: dict[str, Any], row: int) -> None:
    assert ctx["answers"][1]["offset"] == row
    assert ctx["answers"][1]["rows"][0][0].endswith(f"E{row}")


@then("the endpoint received the ASK unchanged")  # noqa: V103
def ask_unchanged(ctx: dict[str, Any]) -> None:
    assert [r["query"] for r in ctx["server"].requests] == ["ASK { ?s ?p ?o }"]


@then("the answer is true")  # noqa: V103
def is_true(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["rows"] == [["true"]]


@then("the request carried a Basic Authorization header")  # noqa: V103
def basic_auth(ctx: dict[str, Any]) -> None:
    assert ctx["server"].requests[0]["headers"]["Authorization"].startswith("Basic ")


@then("the answer is refused as a read-only violation")  # noqa: V103
def refused(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "read_only"


@then("the endpoint received nothing")  # noqa: V103
def received_nothing(ctx: dict[str, Any]) -> None:
    assert ctx["server"].requests == []


@then("the answer is a query error naming the endpoint's complaint")  # noqa: V103
def names_complaint(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "query_error"
    assert "Parse error at line 1" in ctx["answer"]["message"]


@then("the answer holds the rows")  # noqa: V103
def holds_the_rows(ctx: dict[str, Any]) -> None:
    assert "error" not in ctx["answer"]
    assert ctx["answer"]["rows"]


@then("the answer is a timeout")  # noqa: V103
def is_timeout(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "timeout"

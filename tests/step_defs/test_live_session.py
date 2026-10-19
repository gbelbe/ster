"""BDD step definitions for tests/features/mcp/live_session.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import endpoint_cache
from ster import mcp_server as ms
from ster import sparql_endpoint as ep
from ster.cli import _endpoint_plan as plan
from ster.graph_source import source_of
from ster.live_source import LiveSource
from ster.sparql_endpoint import EndpointAuthError, EndpointError, EndpointSource
from tests._fake_endpoint import FakeEndpoint, paged_reply
from tests.unit.test_live_session import BIG, GB, INDIVIDUALS, SMALL, _endpoint_answering

scenarios("../features/mcp/live_session.feature")

LISTING = "SELECT ?s WHERE { ?s ?p ?o } ORDER BY ?s"


@pytest.fixture
def ctx() -> Any:
    ms._REMINDERS.clear()
    state: dict[str, Any] = {}
    yield state
    ms._REMINDERS.clear()
    if "server" in state:
        state["server"].close()


class _Asked:
    def __init__(self) -> None:
        self.default = ""

    def __call__(self, _prompt: str, **options: Any) -> str:
        self.default = options["default"]
        return self.default


@given("an endpoint whose full content does not fit this machine")  # noqa: V103
def does_not_fit(ctx: dict[str, Any]) -> None:
    ctx["info"], ctx["memory"] = BIG, 2 * GB


@given("an endpoint whose full content fits this machine")  # noqa: V103
def fits(ctx: dict[str, Any]) -> None:
    ctx["info"], ctx["memory"] = SMALL, 8 * GB


@given("a live endpoint holding a schema and many individuals")  # noqa: V103
def schema_and_individuals(ctx: dict[str, Any]) -> None:
    ctx["server"] = _endpoint_answering(INDIVIDUALS)


@given("a live endpoint that cannot answer the schema question")  # noqa: V103
def cannot_answer_the_schema(ctx: dict[str, Any]) -> None:
    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 500, "text/plain", b"cannot unfold the construct"
        return paged_reply(["s"], INDIVIDUALS)(query)

    ctx["server"] = FakeEndpoint(reply)


@given("a live endpoint that refuses the credentials")  # noqa: V103
def refuses_credentials(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint((401, "text/plain", b"unauthorized"))


@given("the endpoint is opened live")  # noqa: V103
@when("the endpoint is opened live")  # noqa: V103
def opened_live(ctx: dict[str, Any]) -> None:
    ctx["source"] = EndpointSource(ctx["server"].url, live=True)
    ctx["taxonomy"], ctx["notice"] = ep.loader_for(ctx["source"])(None)


@when("the endpoint is opened live and refused")  # noqa: V103
def opened_live_and_refused(ctx: dict[str, Any]) -> None:
    try:
        ep.loader_for(EndpointSource(ctx["server"].url, live=True))(None)
    except EndpointAuthError as exc:
        ctx["refusal"] = str(exc)


@when("the reader is asked how to open it")  # noqa: V103
def asked(ctx: dict[str, Any]) -> None:
    ctx["ask"] = _Asked()
    plan.choose_live(ctx["info"], ctx["memory"], ctx["ask"])


@when(parsers.parse("an agent runs a listing query for {count:d} rows"))  # noqa: V103
def listing(ctx: dict[str, Any], count: int) -> None:
    params = {"name": "run_sparql", "arguments": {"query": LISTING, "limit": count}}
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, ctx["taxonomy"]
    )
    assert reply is not None
    ctx["answer"] = json.loads(reply["result"]["content"][0]["text"])


@when("a live source is made for a named graph")  # noqa: V103
def named_graph(ctx: dict[str, Any]) -> None:
    try:
        EndpointSource("https://example.org/sparql", live=True, graph="https://example.org/g")
    except EndpointError as exc:
        ctx["refusal"] = str(exc)


@then("live is the default answer")  # noqa: V103
def live_default(ctx: dict[str, Any]) -> None:
    assert ctx["ask"].default == "live"


@then("a copy is the default answer")  # noqa: V103
def copy_default(ctx: dict[str, Any]) -> None:
    assert ctx["ask"].default == "copy"


@then("the session holds the classes and properties")  # noqa: V103
def holds_schema(ctx: dict[str, Any]) -> None:
    assert ctx["taxonomy"].owl_classes
    assert ctx["taxonomy"].owl_properties


@then("the session holds no individual")  # noqa: V103
def no_individual(ctx: dict[str, Any]) -> None:
    assert ctx["taxonomy"].owl_individuals == {}


@then("no copy of the endpoint was saved")  # noqa: V103
def nothing_saved(ctx: dict[str, Any]) -> None:
    assert endpoint_cache.lookup(ctx["source"].url, None, None) is None


@then(parsers.parse("the answer comes from the endpoint with {count:d} rows"))  # noqa: V103
def from_endpoint(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["answer"]["rows"]) == count
    assert ctx["answer"]["truncated"] is True


@then(parsers.parse("the endpoint was asked for {count:d} rows"))  # noqa: V103
def asked_for(ctx: dict[str, Any], count: int) -> None:
    assert ctx["server"].requests[-1]["query"].endswith(f"LIMIT {count}")


@then("the notice says queries go to the endpoint and the tree shows the schema only")  # noqa: V103
def notice(ctx: dict[str, Any]) -> None:
    assert "queries go to the endpoint" in ctx["notice"]
    assert "schema only" in ctx["notice"]


@then("the session opens with an empty tree")  # noqa: V103
def empty_tree(ctx: dict[str, Any]) -> None:
    assert ctx["taxonomy"].owl_classes == {}
    assert ctx["taxonomy"].owl_properties == {}


@then("the notice says the schema could not be read and gives the reason")  # noqa: V103
def schema_unread(ctx: dict[str, Any]) -> None:
    assert "schema could not be read" in ctx["notice"]
    assert "cannot unfold the construct" in ctx["notice"]


@then("queries still go to the endpoint")  # noqa: V103
def queries_go_on(ctx: dict[str, Any]) -> None:
    assert isinstance(source_of(ctx["taxonomy"]), LiveSource)


@then("the opening fails with the refusal")  # noqa: V103
def opening_refused(ctx: dict[str, Any]) -> None:
    assert "401" in ctx["refusal"] or "unauthorized" in ctx["refusal"].lower()


@then("it is refused with a reason")  # noqa: V103
def refused(ctx: dict[str, Any]) -> None:
    assert "default graph" in ctx["refusal"]

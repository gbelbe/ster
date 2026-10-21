"""BDD step definitions for tests/features/cli/serve_endpoint.feature."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster.graph_source import live_endpoint_of
from ster.live_schema import schema_parts
from tests._fake_endpoint import FakeEndpoint
from tests._serve_harness import TOKEN, Served, serve_cli
from tests.unit.test_live_session import _endpoint_answering

scenarios("../features/cli/serve_endpoint.feature")

TTL = "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n<https://example.org/A> a owl:Class .\n"
LISTING = "SELECT ?s WHERE { ?s ?p ?o } ORDER BY ?s"
UNAVAILABLE = 503  # HTTP: no file behind the session, so no edit can be saved


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    state: dict[str, Any] = {"monkeypatch": monkeypatch, "tmp": tmp_path, "servers": []}
    yield state
    for server in state["servers"]:
        server.close()


def _file(ctx: dict[str, Any]) -> Path:
    path = ctx["tmp"] / "o.ttl"
    path.write_text(TTL)
    return path


def _serve(ctx: dict[str, Any], *args: str) -> Served:
    ctx["served"] = serve_cli(ctx["monkeypatch"], ctx["tmp"], list(args))
    return ctx["served"]


@given("an endpoint that answers")  # noqa: V103
def answering(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = _endpoint_answering()
    ctx["servers"].append(ctx["endpoint"])


@given("an endpoint that refuses the login")  # noqa: V103
def refusing(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = FakeEndpoint((401, "text/plain", b"unauthorized"))
    ctx["servers"].append(ctx["endpoint"])


@given("a file and an endpoint that answers")  # noqa: V103
def file_and_endpoint(ctx: dict[str, Any]) -> None:
    answering(ctx)
    ctx["file"] = _file(ctx)


@when("the reader serves it with --endpoint")  # noqa: V103
def serve_it(ctx: dict[str, Any]) -> None:
    _serve(ctx, "--endpoint", ctx["endpoint"].url)


@when("the reader serves a file and gives --endpoint")  # noqa: V103
def serve_both(ctx: dict[str, Any]) -> None:
    _serve(ctx, str(_file(ctx)), "--endpoint", "https://example.org/sparql")


@when("the reader serves with neither a file nor --endpoint")  # noqa: V103
def serve_neither(ctx: dict[str, Any]) -> None:
    _serve(ctx)


@when("the reader serves an endpoint and gives --context-files")  # noqa: V103
def serve_context(ctx: dict[str, Any]) -> None:
    _serve(ctx, "--endpoint", "https://example.org/sparql", "-x", str(_file(ctx)))


@when("an agent runs a SELECT through the MCP server")  # noqa: V103
def agent_select(ctx: dict[str, Any]) -> None:
    ctx["served"].wait_until_warm()
    ctx["reply"] = ctx["served"].mcp("run_sparql", {"query": LISTING, "limit": 5})


@when("a client asks the API to add a class")  # noqa: V103
def add_class(ctx: dict[str, Any]) -> None:
    client = ctx["served"].client
    body = {"child_uri": "https://example.org/A", "parent_uri": "https://example.org/B"}
    ctx["api"] = client.post(
        "/api/class-parent", json=body, headers={"Authorization": f"Bearer {TOKEN}"}
    )


@when("each is served in turn")  # noqa: V103
def each_in_turn(ctx: dict[str, Any]) -> None:
    ctx["from_file"] = serve_cli(ctx["monkeypatch"], ctx["tmp"], [str(ctx["file"])])
    ctx["from_endpoint"] = serve_cli(
        ctx["monkeypatch"], ctx["tmp"], ["--endpoint", ctx["endpoint"].url]
    )


@then("the query reached the endpoint")  # noqa: V103
def query_reached(ctx: dict[str, Any]) -> None:
    text = json.dumps(ctx["reply"])
    assert "error" not in ctx["reply"], text
    assert any(LISTING in r["query"] for r in ctx["endpoint"].requests), text


@then("the endpoint was not copied")  # noqa: V103
def not_copied(ctx: dict[str, Any]) -> None:
    asked = {r["query"] for r in ctx["endpoint"].requests if r["query"].startswith("CONSTRUCT")}
    # the schema, term by term, and nothing else: no question ever asks for the data itself
    assert asked == {part.query for part in schema_parts()}
    assert live_endpoint_of(ctx["served"].app.state._ster["taxonomy"]) is not None


@then("the banner shows the MCP address and the token")  # noqa: V103
def banner(ctx: dict[str, Any]) -> None:
    assert "/mcp" in ctx["served"].banner
    assert f"Token: {TOKEN}" in ctx["served"].banner


@then("the command stops saying to give a file or --endpoint, not both")  # noqa: V103
def not_both(ctx: dict[str, Any]) -> None:
    assert ctx["served"].exit_code != 0
    assert "not both" in ctx["served"].banner


@then("the command stops saying a file or --endpoint is needed")  # noqa: V103
def one_needed(ctx: dict[str, Any]) -> None:
    assert ctx["served"].exit_code != 0
    assert "--endpoint" in ctx["served"].banner


@then("the command stops saying context files need a file")  # noqa: V103
def context_needs_file(ctx: dict[str, Any]) -> None:
    assert ctx["served"].exit_code != 0
    assert "needs a FILE" in ctx["served"].banner


@then("the API answers that editing is unavailable")  # noqa: V103
def editing_unavailable(ctx: dict[str, Any]) -> None:
    assert ctx["api"].status_code == UNAVAILABLE
    assert "unavailable" in ctx["api"].text


@then("the command stops with the refusal")  # noqa: V103
def stops(ctx: dict[str, Any]) -> None:
    assert ctx["served"].exit_code != 0
    assert "401" in ctx["served"].banner


@then("no server was started")  # noqa: V103
def none_started(ctx: dict[str, Any]) -> None:
    assert not ctx["served"].started


@then("both start the API with the same token, routes and MCP address")  # noqa: V103
def same_start(ctx: dict[str, Any]) -> None:
    file_run, endpoint_run = ctx["from_file"], ctx["from_endpoint"]
    assert {r.path for r in file_run.app.routes} == {r.path for r in endpoint_run.app.routes}
    assert (file_run.host, file_run.port) == (endpoint_run.host, endpoint_run.port)
    assert f"Token: {TOKEN}" in file_run.banner
    assert f"Token: {TOKEN}" in endpoint_run.banner

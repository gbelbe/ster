"""BDD step definitions for tests/features/api/ster_query.feature."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from ster import compose_query, server_app, server_settings
from tests.support.fake_endpoint import FakeEndpoint, paged_reply

scenarios("../../features/api/ster_query.feature")

ROW = "https://example.org/a"
QUERY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"
APP, OUT, REPLY, HOME, SERVER, STDERR = "app", "out", "reply", "home", "server", "stderr"
DEV_TOKEN = "dev-token"
OK, UNAUTHORIZED = 200, 401


@pytest.fixture
def ctx(monkeypatch, tmp_path: Path) -> dict[str, Any]:
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "home" / "api_token")
    monkeypatch.setattr(server_app, "_loader", None)
    apps: list = []
    monkeypatch.setattr("uvicorn.run", lambda app, **_kwargs: apps.append(app))
    state: dict[str, Any] = {HOME: tmp_path / "home", "apps": apps}
    yield state
    if SERVER in state:
        state[SERVER].close()


def _start(ctx: dict[str, Any], *flags: str) -> None:
    ctx[SERVER] = FakeEndpoint(paged_reply(["s"], [[ROW]]))
    out = io.StringIO()
    compose_query.main([*flags, "--endpoint", ctx[SERVER].url], {}, out)
    ctx[OUT] = out.getvalue()
    ctx[APP] = ctx["apps"][-1]


def _rpc(app, token: str | None, method: str, params: dict | None = None):
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return TestClient(app).post("/mcp", json=body, headers=headers)


@given(parsers.parse('ster-query started on an endpoint with the token "{token}"'))  # noqa: V103
def started_with_token(ctx, token):
    _start(ctx, "--token", token)


@given("ster-query started on an endpoint without a token")  # noqa: V103
def started_without_token(ctx):
    _start(ctx)


@when(parsers.parse('a client asks for the tools with the token "{token}"'))  # noqa: V103
def client_lists_tools(ctx, token):
    ctx[REPLY] = _rpc(ctx[APP], token, "tools/list")


@when("ster-query is started without an endpoint")  # noqa: V103
def started_without_endpoint(ctx, capsys):
    with pytest.raises(SystemExit) as raised:
        compose_query.parse([], {})
    ctx["exit"] = raised.value.code
    ctx[STDERR] = capsys.readouterr().err


@then("the answer lists the query tools")  # noqa: V103
def lists_tools(ctx):
    assert ctx[REPLY].status_code == OK
    names = {tool["name"] for tool in ctx[REPLY].json()["result"]["tools"]}
    assert {"run_sparql", "get_overview", "get_vocabulary", "search_entities"} <= names


@then("a query is answered by the endpoint")  # noqa: V103
def query_answered(ctx):
    reply = _rpc(
        ctx[APP], DEV_TOKEN, "tools/call", {"name": "run_sparql", "arguments": {"query": QUERY}}
    )
    assert json.loads(reply.json()["result"]["content"][0]["text"])["rows"] == [[ROW]]


@then("the client is refused")  # noqa: V103
def refused(ctx):
    assert ctx[REPLY].status_code == UNAUTHORIZED


@then("the generated token is printed once and opens the door")  # noqa: V103
def generated_token(ctx):
    line = next(line for line in ctx[OUT].splitlines() if "Token (generated" in line)
    assert _rpc(ctx[APP], line.rsplit(": ", 1)[1], "tools/list").status_code == OK
    assert ctx[OUT].count("Token (generated") == 1


@then("nothing was written to the home folder")  # noqa: V103
def nothing_written(ctx):
    assert not ctx[HOME].exists()


@then("it stops with a usage error that names the flag and the variable")  # noqa: V103
def usage_error(ctx):
    assert ctx["exit"] == compose_query.USAGE_ERROR
    assert "--endpoint" in ctx[STDERR]
    assert "STER_ENDPOINT" in ctx[STDERR]

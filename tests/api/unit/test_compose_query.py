"""``ster-query``: configured by flags or the environment, serves one endpoint live, keeps nothing in the home folder."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from ster import compose_query, server_app, server_settings
from ster.compose_query import main, parse, source_of
from tests.support.fake_endpoint import FakeEndpoint, paged_reply

URL = "https://e.example/sparql"
TOKEN = "a-token-for-the-test"
FLAG_URL = "https://flag.example/sparql"
ENV_PORT = 9001
FLAG_PORT = 9002
TOKEN_LENGTH = 40
BEARER = "Authorization"
FLAG_ENDPOINT, FLAG_HEADER, FLAG_TOKEN = "--endpoint", "--header", "--token"
READER, SECRET, TOOLS_LIST = "reader", "s3cret", "tools/list"
OK, UNAUTHORIZED = 200, 401
WAIT_S = 30.0


def _env(**values: str) -> dict[str, str]:
    return dict(values)


def test_the_endpoint_is_required_and_its_absence_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as raised:
        parse([], _env())

    assert raised.value.code == compose_query.USAGE_ERROR
    assert "an endpoint is required: --endpoint URL or STER_ENDPOINT" in capsys.readouterr().err


def test_the_endpoint_may_come_from_the_environment():
    assert parse([], _env(STER_ENDPOINT=URL)).endpoint.url == URL


def test_a_flag_wins_over_its_variable():
    config = parse(
        [FLAG_ENDPOINT, FLAG_URL, "--port", str(FLAG_PORT), "--host", "10.0.0.5"],
        _env(STER_ENDPOINT=URL, STER_PORT=str(ENV_PORT), STER_HOST="0.0.0.0"),  # noqa: S104
    )

    assert (config.endpoint.url, config.port, config.host) == (FLAG_URL, FLAG_PORT, "10.0.0.5")


def test_the_defaults_bind_the_loopback_on_the_usual_port_with_the_endpoints_own_wait():
    config = parse([], _env(STER_ENDPOINT=URL))

    assert (config.host, config.port) == (compose_query.DEFAULT_HOST, compose_query.DEFAULT_PORT)
    assert config.endpoint.timeout == compose_query.DEFAULT_TIMEOUT
    assert config.endpoint.login is None
    assert config.endpoint.password == ""


def test_a_given_token_is_used_and_not_called_generated():
    config = parse([FLAG_TOKEN, TOKEN], _env(STER_ENDPOINT=URL))

    assert (config.token.value, config.token.generated) == (TOKEN, False)


def test_the_token_may_come_from_the_environment():
    config = parse([], _env(STER_ENDPOINT=URL, STER_TOKEN=TOKEN))

    assert (config.token.value, config.token.generated) == (TOKEN, False)


def test_a_token_that_is_not_given_is_generated_and_differs_each_time():
    first = parse([], _env(STER_ENDPOINT=URL))
    second = parse([], _env(STER_ENDPOINT=URL))

    assert first.token.generated is True
    assert len(first.token.value) >= TOKEN_LENGTH
    assert first.token.value != second.token.value


def test_the_password_is_read_from_the_environment_only():
    config = parse(["--user", READER], _env(STER_ENDPOINT=URL, STER_ENDPOINT_PASSWORD=SECRET))

    assert (config.endpoint.login, config.endpoint.password) == (READER, SECRET)
    with pytest.raises(SystemExit):
        parse(["--password", SECRET], _env(STER_ENDPOINT=URL))  # there is no such flag


def test_the_login_may_come_from_the_environment():
    assert parse([], _env(STER_ENDPOINT=URL, STER_ENDPOINT_USER=READER)).endpoint.login == READER


def test_headers_come_from_flags_and_from_the_environment_one_a_line():
    config = parse(
        [FLAG_HEADER, "X-Two: 2"],
        _env(STER_ENDPOINT=URL, STER_ENDPOINT_HEADERS="X-One: 1\n\nAuthorization: Bearer abc"),
    )

    assert config.endpoint.headers == (
        ("X-One", "1"),
        ("Authorization", "Bearer abc"),
        ("X-Two", "2"),
    )


def test_a_header_without_a_name_and_a_colon_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as raised:
        parse([FLAG_HEADER, "not a header"], _env(STER_ENDPOINT=URL))

    assert raised.value.code == compose_query.USAGE_ERROR
    assert "A header is written 'Name: value'" in capsys.readouterr().err


def test_a_port_that_is_not_a_number_is_a_usage_error(capsys):
    with pytest.raises(SystemExit):
        parse([], _env(STER_ENDPOINT=URL, STER_PORT="eighty"))

    assert "eighty" in capsys.readouterr().err


def test_the_source_is_the_endpoint_kept_live_with_what_it_needs_to_be_asked():
    config = parse(
        ["--user", READER, FLAG_HEADER, "X-A: 1", "--timeout", str(WAIT_S)],
        _env(STER_ENDPOINT=URL, STER_ENDPOINT_PASSWORD="pw"),
    )

    source = source_of(config)

    assert (source.url, source.live, source.login, source.password) == (URL, True, READER, "pw")
    assert source.headers == (("X-A", "1"),)
    assert source.timeout == WAIT_S


def test_an_endpoint_that_is_not_http_is_refused_before_anything_starts(capsys):
    code = main([FLAG_ENDPOINT, "ftp://e.example/x"], _env(), io.StringIO())

    assert code == compose_query.USAGE_ERROR
    assert "ster-query:" in capsys.readouterr().err


@pytest.fixture
def served(monkeypatch, tmp_path: Path):
    """``ster-query`` run to the point of serving: the app it would hand to uvicorn, and what it printed."""
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "home" / "api_token")
    monkeypatch.setattr(server_app, "_loader", None)
    endpoint = FakeEndpoint(paged_reply(["s"], [["https://example.org/a"]]))
    apps: list = []
    monkeypatch.setattr("uvicorn.run", lambda app, **_kwargs: apps.append(app))

    def run(*argv: str, **env: str):
        out = io.StringIO()
        code = main([*argv, FLAG_ENDPOINT, endpoint.url], _env(**env), out)
        return code, out.getvalue(), apps[-1] if apps else None

    yield run
    endpoint.close()


def _call(app, token: str | None, method: str, params: dict | None = None):
    headers = {BEARER: f"Bearer {token}"} if token is not None else {}
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return TestClient(app).post("/mcp", json=body, headers=headers)


def test_it_serves_the_tools_over_http_to_a_client_with_the_token(served):
    code, _out, app = served(FLAG_TOKEN, TOKEN)

    reply = _call(app, TOKEN, TOOLS_LIST)

    assert code == 0
    assert reply.status_code == OK
    names = [tool["name"] for tool in reply.json()["result"]["tools"]]
    assert {"run_sparql", "get_overview", "get_vocabulary", "search_entities", "get_entity"} <= set(
        names
    )


def test_a_missing_or_a_wrong_token_is_refused(served):
    _code, _out, app = served(FLAG_TOKEN, TOKEN)

    assert _call(app, None, TOOLS_LIST).status_code == UNAUTHORIZED
    assert _call(app, "not-the-token", TOOLS_LIST).status_code == UNAUTHORIZED


def test_a_query_is_answered_by_the_endpoint(served):
    _code, _out, app = served(FLAG_TOKEN, TOKEN)

    reply = _call(
        app,
        TOKEN,
        "tools/call",
        {"name": "run_sparql", "arguments": {"query": "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"}},
    )

    result = json.loads(reply.json()["result"]["content"][0]["text"])
    assert result["rows"] == [["https://example.org/a"]]


def test_a_generated_token_is_printed_once_and_kept_nowhere(served, tmp_path):
    _code, out, app = served()

    printed = next(line for line in out.splitlines() if "Token (generated" in line)
    token = printed.rsplit(": ", 1)[1]
    assert _call(app, token, TOOLS_LIST).status_code == OK
    assert not (tmp_path / "home").exists()  # nothing was written to the home folder


def test_a_token_that_was_given_is_not_printed(served):
    _code, out, _app = served(FLAG_TOKEN, TOKEN)

    assert TOKEN not in out
    assert "Token (generated" not in out
    assert "MCP : http://127.0.0.1:8765/mcp" in out

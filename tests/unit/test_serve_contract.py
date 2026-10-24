"""``ster serve FILE`` and ``ster serve --endpoint URL`` start the same server.

Both go through one start-up (``api_server.serve_target``); this pins what a client sees of it, so a step added
for one and forgotten for the other fails here instead of in front of a user.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.support.serve_harness import TOKEN, Served, serve_cli
from tests.unit.test_live_session import _endpoint_answering

UNAUTHORIZED, OK = 401, 200  # HTTP status codes
TTL = "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n<https://example.org/A> a owl:Class .\n"


@pytest.fixture(params=["file", "endpoint"])
def served(request, monkeypatch, tmp_path: Path) -> Served:
    if request.param == "file":
        path = tmp_path / "o.ttl"
        path.write_text(TTL)
        yield serve_cli(monkeypatch, tmp_path, [str(path)])
        return
    endpoint = _endpoint_answering()
    try:
        yield serve_cli(monkeypatch, tmp_path, ["--endpoint", endpoint.url])
    finally:
        endpoint.close()


def _routes(result: Served) -> set[str]:
    return {getattr(route, "path", "") for route in result.app.routes}


@pytest.fixture
def both(monkeypatch, tmp_path: Path):
    """The same project served from a file and from an endpoint: (from_file, from_endpoint)."""
    path = tmp_path / "o.ttl"
    path.write_text(TTL)
    endpoint = _endpoint_answering()
    try:
        yield (
            serve_cli(monkeypatch, tmp_path, [str(path)]),
            serve_cli(monkeypatch, tmp_path, ["--endpoint", endpoint.url]),
        )
    finally:
        endpoint.close()


def test_both_targets_build_the_same_app_routes(both):
    from_file, from_endpoint = both

    assert _routes(from_file) == _routes(from_endpoint)


def test_both_targets_print_the_same_banner_lines(both):
    from_file, from_endpoint = both

    def shape(banner: str) -> list[str]:
        lines = [line.strip() for line in banner.splitlines() if line.strip()]
        return [re.sub(r"Source:.*", "Source:", line) for line in lines]

    assert shape(from_file.banner) == shape(from_endpoint.banner)


def test_both_targets_require_the_same_token_on_mcp_and_api(served: Served):
    client = served.client
    signed = {"Authorization": f"Bearer {TOKEN}"}

    assert client.post("/mcp", json={}).status_code == UNAUTHORIZED
    assert client.get("/api/version").status_code == UNAUTHORIZED
    assert client.get("/api/version", headers=signed).status_code == OK


def test_both_targets_say_where_the_mcp_server_is(served: Served):
    assert "/mcp" in served.banner
    assert f"Token: {TOKEN}" in served.banner

"""BDD step definitions for server startup scenarios."""

from __future__ import annotations

import threading
import types
import urllib.request
from http import HTTPStatus
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import server_settings
from tests.support.web_app import web_app  # noqa: F401  # fixture, see the pytestmark below

pytestmark = [pytest.mark.server_own, pytest.mark.usefixtures("web_app")]  # noqa: V107  # pytest reads it

scenarios("../../features/api/server_startup.feature")

NS = "https://example.org/onto#"
_MINIMAL_TTL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
<https://example.org/test> a owl:Ontology .
<https://example.org/onto#Animal> a owl:Class .
"""


def _make_taxonomy():
    from ster.model import RDFClass, Taxonomy

    tax = Taxonomy()
    tax.owl_classes[NS + "Animal"] = RDFClass(uri=NS + "Animal")
    return tax


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    yield {"tmp_path": tmp_path, "monkeypatch": monkeypatch}
    # Starting the real server also starts the warm-up thread, which writes into the cache folder. Left running
    # it wrote there while the next test's fixture was emptying that folder (FileExistsError, CI-only, as the
    # warm-up there is slower): the scenario that started it waits for it to finish.
    for thread in threading.enumerate():
        if thread.name == "ster-warmup":
            thread.join(timeout=60)


# ── Given ─────────────────────────────────────────────────────────────────────


@given('server config is set to URL "http://127.0.0.1" and port 9111')
def given_config_9111(ctx):
    _write_config(ctx, "http://127.0.0.1", 9111)


@given('server config is set to URL "http://127.0.0.1" and port 9222')
def given_config_9222(ctx):
    _write_config(ctx, "http://127.0.0.1", 9222)


@given('server config is set to URL "http://127.0.0.1" and port 9333')
def given_config_9333(ctx):
    _write_config(ctx, "http://127.0.0.1", 9333)


@given("server config is set to a free port")
def given_config_free_port(ctx):
    # An OS-assigned free port: real servers leak a daemon for the session, so a
    # fixed port collides with a leftover/TIME_WAIT socket across CI's 3 runs.
    import socket as _socket

    with _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    _write_config(ctx, "http://127.0.0.1", port)


def _write_config(ctx, url: str, port: int) -> None:
    import ster.api_server as srv

    mp = ctx["monkeypatch"]
    tmp = ctx["tmp_path"]

    # Server lifecycle lives in api_server; viz_vowl only injects the HTML renderer.
    mp.setattr(srv, "_bg", srv._Background())

    cfg_file = tmp / "server_config.json"
    mp.setattr(server_settings, "_SERVER_CONFIG_FILE", cfg_file)
    server_settings.save_server_config(url, port)

    token_file = tmp / "api_token"
    token_file.write_text("test-token")
    mp.setattr(server_settings, "_TOKEN_FILE", token_file)

    ctx["url"] = url
    ctx["port"] = port


# ── When ──────────────────────────────────────────────────────────────────────


@when("_start_api_server is invoked")
def when_start_api_server(ctx):
    import ster.viz_vowl as vv

    captured: dict = {}
    config_ready = threading.Event()

    class FakeConfig:  # noqa: V102  # uvicorn.Server builds it from the patched uvicorn.Config
        def __init__(self, app, host, port, log_level="info"):  # noqa: A002
            captured["host"] = host
            captured["port"] = port
            config_ready.set()

    class FakeServer:
        def __init__(self, config):
            pass

        async def serve(self) -> None:
            pass

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def connect_ex(self, addr):
            return 0

    fake_socket_mod = types.SimpleNamespace(socket=lambda *a, **kw: FakeSocket())

    with (
        patch("uvicorn.Config", FakeConfig),
        patch("uvicorn.Server", FakeServer),
        patch("ster.viz_vowl._server.socket", fake_socket_mod),
    ):
        vv._start_api_server(_make_taxonomy(), None)

    config_ready.wait(timeout=5)
    ctx["uvicorn_cfg"] = captured


@when("serve() is called without explicit host or port")
def when_serve_no_override(ctx):
    _run_serve(ctx, {})


@when("serve() is called with explicit port 9444")
def when_serve_explicit_port(ctx):
    _run_serve(ctx, {"port": 9444})


def _run_serve(ctx, overrides: dict) -> None:
    import ster.api_server as srv

    ttl_file = ctx["tmp_path"] / "test.ttl"
    ttl_file.write_text(_MINIMAL_TTL)

    captured: dict = {}

    def fake_run(app, host, port, log_level="info"):  # noqa: A002
        captured["host"] = host
        captured["port"] = port

    with (
        patch("uvicorn.run", fake_run),
        patch("ster.api_server._start_file_watcher"),
    ):
        srv.serve(ttl_file, **overrides)

    ctx["uvicorn_run"] = captured


@when("the server is started via _start_api_server")
def when_real_server_start(ctx):
    import ster.viz_vowl as vv

    result = vv._start_api_server(_make_taxonomy(), None)
    ctx["server_started"] = result


# ── Then ──────────────────────────────────────────────────────────────────────


@then("uvicorn.Config was called with port 9111")
def then_cfg_port_9111(ctx):
    assert ctx["uvicorn_cfg"]["port"] == 9111


@then('uvicorn.Config was called with host "127.0.0.1"')
def then_cfg_host(ctx):
    assert ctx["uvicorn_cfg"]["host"] == "127.0.0.1"


@then("uvicorn.run was called with port 9333")
def then_run_port_9333(ctx):
    assert ctx["uvicorn_run"]["port"] == 9333


@then('uvicorn.run was called with host "127.0.0.1"')
def then_run_host(ctx):
    assert ctx["uvicorn_run"]["host"] == "127.0.0.1"


@then("uvicorn.run was called with port 9444")
def then_run_port_9444(ctx):
    assert ctx["uvicorn_run"]["port"] == 9444


@then("GET /api/graph on the configured port returns HTTP 200")
def then_real_server_200(ctx):
    assert ctx["server_started"] is True
    req = urllib.request.Request(
        f"http://127.0.0.1:{ctx['port']}/api/graph",
        headers={"Authorization": "Bearer test-token"},
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == HTTPStatus.OK

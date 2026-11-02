"""Running ``ster serve`` for a test: the command line in, the app uvicorn would have run out."""

from __future__ import annotations

import io
import time
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from ster import server_app, server_settings, warmup
from ster.cli import app as cli
from ster.cli._app import load_server_app

TOKEN = "test-token"


@dataclass
class Served:
    app: Any = None
    host: str = ""
    port: int = 0
    banner: str = ""
    exit_code: int = 0
    started: bool = False

    @property
    def client(self) -> TestClient:
        return TestClient(self.app)

    def wait_until_warm(self, seconds: float = 10.0) -> None:
        """Block until the background warm-up has finished, so a tool call is answered, not told to wait."""
        taxonomy = self.app.state._ster["taxonomy"]
        deadline = time.monotonic() + seconds
        while warmup.loading_seconds(taxonomy) is not None and time.monotonic() < deadline:
            time.sleep(0.05)

    def mcp(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """A tools/call on the MCP route, with the token."""
        reply = self.client.post(
            "/mcp",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            },
        )
        return reply.json()


def serve_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, args: list[str]) -> Served:
    """``ster serve …`` with uvicorn replaced by a recorder and the machine's own servers left alone."""
    token_file = tmp_path / "api_token"
    token_file.write_text(TOKEN)
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", token_file)
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")
    monkeypatch.setattr("ster.cli._serve._claim_serve_port", lambda *_a, **_k: None)
    monkeypatch.setattr("ster.cli._serve._warn_about_other_servers", lambda: None)
    server_app.install(load_server_app)
    served = Served()

    def fake_run(app: Any, host: str, port: int, **_options: Any) -> None:
        served.app, served.host, served.port, served.started = app, host, port, True

    out = io.StringIO()
    with (
        patch("uvicorn.run", fake_run),
        patch("ster.api_server._start_file_watcher"),
        redirect_stdout(out),
    ):
        result = CliRunner().invoke(cli, ["serve", *args])
    served.exit_code = result.exit_code
    served.banner = out.getvalue() + result.output
    return served

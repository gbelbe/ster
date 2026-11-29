"""What the serve scenarios share: a server that only records how it was started, and reading a list of names."""

from __future__ import annotations

from typing import Any

import pytest


def record_serve_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Stop ``ster serve`` short of binding a port; each start is appended to the returned list."""
    monkeypatch.setattr("ster.cli._serve._claim_serve_port", lambda *_a, **_k: None)
    monkeypatch.setattr("ster.cli._serve._warn_about_other_servers", lambda: None)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "ster.api_server.serve", lambda file, **options: calls.append({"file": file, **options})
    )
    return calls


def names_in(quoted: str) -> list[str]:
    """``"a.ttl", "b.ttl" and "c.ttl"`` as the three names."""
    return [
        part.strip().strip('"') for part in quoted.replace(" and ", ", ").split(",") if part.strip()
    ]

"""The overview of a graph held here keeps its exact figures (the live one is in test_live_overview)."""

from __future__ import annotations

from ster import mcp_context
from tests.unit.test_live_session import SCHEMA_TTL


def test_local_overview_is_unchanged(tmp_path):
    from ster import store  # noqa: PLC0415

    path = tmp_path / "o.ttl"
    path.write_bytes(SCHEMA_TTL)

    overview = mcp_context.overview(store.load(path))

    assert "mode" not in overview
    assert "schema" not in overview
    assert "not_measured" not in overview
    assert isinstance(overview["counts"]["individuals"], int)
    assert isinstance(overview["graph"]["triples"], int)

"""The state a live endpoint leaves behind, forgotten around each test (shared by the bricks that touch it)."""

import pytest


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def fresh_live_state(monkeypatch, tmp_path):
    """No settings file and no memory of an endpoint's timeouts or server errors, before and after each test.

    Each test meets its endpoint new, and none can read or write the real ``endpoint.json`` by accident.
    """
    from ster import live_breaker, live_engine_errors, sparql_endpoint

    monkeypatch.setattr(sparql_endpoint, "_CONFIG_FILE", tmp_path / "endpoint.json")
    live_breaker.reset_breakers()
    live_engine_errors.reset_counts()
    yield
    live_engine_errors.reset_counts()
    live_breaker.reset_breakers()

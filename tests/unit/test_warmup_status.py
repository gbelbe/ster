"""A client can ask how far a graph's warm-up has got, with an estimate when ster has seen this file before."""

from __future__ import annotations

import json
import threading

import pytest
from fastapi.testclient import TestClient

from ster import warmup
from ster.api import SSEBroadcaster, create_app
from ster.model import Taxonomy

AUTH = {"Authorization": "Bearer tok"}


@pytest.fixture(autouse=True)
def durations_file(tmp_path, monkeypatch):
    path = tmp_path / "warmup_durations.json"
    monkeypatch.setattr(warmup, "_DURATIONS_FILE", path)
    return path


@pytest.fixture
def loading(monkeypatch, tmp_path):
    """A taxonomy for a named file, whose warm-up is held open until the test lets it finish."""
    release = threading.Event()
    monkeypatch.setattr("ster.mcp_context.overview", lambda *_a: release.wait(5))
    monkeypatch.setattr("ster.mcp_context.vocabulary", lambda *_a: None)
    tax = Taxonomy()
    tax.file_path = tmp_path / "big.ttl"
    warmup.start(tax)
    yield tax
    release.set()
    warmup._current["done"].wait(5)


def test_a_graph_still_warming_is_not_ready(loading):
    status = warmup.status(loading)

    assert status["ready"] is False
    assert isinstance(status["seconds"], int)


def test_a_graph_that_was_never_warmed_is_ready():
    assert warmup.status(Taxonomy()) == {"ready": True}


def test_ready_once_the_warmup_finishes(loading):
    warmup._current["done"].set()

    assert warmup.status(loading) == {"ready": True}


def test_no_estimate_for_a_file_ster_has_not_warmed_before(loading):
    status = warmup.status(loading)

    assert status["estimate_seconds"] is None
    assert status["percent"] is None


def test_the_estimate_is_how_long_this_file_took_last_time(loading):
    warmup.remember(loading, 120)
    warmup._current["since"] -= 60  # a minute in

    status = warmup.status(loading)

    assert status["estimate_seconds"] == 120
    assert 45 <= status["percent"] <= 55


def test_percent_never_reaches_100_while_still_loading_regression(loading):
    # Root cause of a bar stuck on "100 %" for minutes: a file slower than its last run
    # overshoots the estimate, and elapsed/estimate passes 1. Loading is not done until
    # ster says so, so the figure stops short.
    warmup.remember(loading, 10)
    warmup._current["since"] -= 600

    assert warmup.status(loading)["percent"] == 99


def test_the_latest_run_replaces_the_earlier_estimate(loading):
    warmup.remember(loading, 30)
    warmup.remember(loading, 45)

    assert warmup.status(loading)["estimate_seconds"] == 45


def test_estimates_are_kept_per_file(loading, tmp_path):
    other = Taxonomy()
    other.file_path = tmp_path / "small.ttl"
    warmup.remember(other, 3)

    assert warmup.status(loading)["estimate_seconds"] is None


def test_a_model_with_no_file_remembers_nothing(durations_file):
    warmup.remember(Taxonomy(), 30)

    assert not durations_file.exists()


def test_an_unwritable_store_does_not_break_warmup(loading, durations_file):
    durations_file.mkdir()  # a directory where the file should be: writing raises OSError

    warmup.remember(loading, 30)

    assert warmup.status(loading)["estimate_seconds"] is None


def test_a_corrupt_store_is_ignored(loading, durations_file):
    durations_file.write_text("{not json")

    assert warmup.status(loading)["estimate_seconds"] is None


def test_a_finished_warmup_remembers_its_duration(monkeypatch, tmp_path):
    monkeypatch.setattr("ster.mcp_context.overview", lambda *_a: None)
    monkeypatch.setattr("ster.mcp_context.vocabulary", lambda *_a: None)
    tax = Taxonomy()
    tax.file_path = tmp_path / "ok.ttl"

    warmup.start(tax)
    warmup._current["done"].wait(5)

    assert str(tax.file_path) in json.loads(warmup._DURATIONS_FILE.read_text())


def test_a_failed_warmup_does_not_become_the_estimate(monkeypatch, tmp_path):
    def boom(*_a):
        raise RuntimeError("bad file")

    monkeypatch.setattr("ster.mcp_context.overview", boom)
    monkeypatch.setattr("ster.mcp_context.vocabulary", lambda *_a: None)
    tax = Taxonomy()
    tax.file_path = tmp_path / "bad.ttl"

    warmup.start(tax)
    warmup._current["done"].wait(5)

    assert not warmup._DURATIONS_FILE.exists()


def test_the_warmup_endpoint_answers_while_the_graph_loads(loading, tmp_path):
    # /api/overview refuses with 503 until the graph is ready; this one exists to be asked meanwhile.
    app = create_app(loading, "tok", SSEBroadcaster(), lambda t: None, file_path=tmp_path / "q.ttl")

    response = TestClient(app).get("/api/warmup", headers=AUTH)

    assert response.status_code == 200
    assert response.json()["ready"] is False


def test_the_warmup_endpoint_reports_ready_for_a_settled_graph(tmp_path):
    app = create_app(
        Taxonomy(), "tok", SSEBroadcaster(), lambda t: None, file_path=tmp_path / "q.ttl"
    )

    assert TestClient(app).get("/api/warmup", headers=AUTH).json() == {"ready": True}


def test_the_warmup_endpoint_needs_the_token(tmp_path):
    app = create_app(
        Taxonomy(), "tok", SSEBroadcaster(), lambda t: None, file_path=tmp_path / "q.ttl"
    )

    assert TestClient(app).get("/api/warmup").status_code == 401

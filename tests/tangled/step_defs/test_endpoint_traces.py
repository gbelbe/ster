"""Step definitions for features/cli/endpoint_traces.feature."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import endpoint_cache as cache
from ster import graph_origin as origin
from ster.plugins.query_trace import sessions
from ster.project import session_home
from ster.query_trace import JsonlTraceRecorder

scenarios("../../features/cli/endpoint_traces.feature")

FETCHED = datetime(2026, 10, 11, 9, 0, tzinfo=UTC)


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict[str, Any]:
    monkeypatch.chdir(tmp_path)
    return {"root": tmp_path}


def _on_endpoint(url: str) -> None:
    origin.set_origin(
        origin.GraphOrigin(
            scope=origin.EndpointScope(url, None, False, cache.key_for(url, None, None)),
            fetched_at=FETCHED,
            loaded_at=datetime.now(UTC),
            triples=4000,
            truncated=False,
            limit=None,
            loaded_from="endpoint",
        )
    )


def _record(directory) -> None:
    recorder = JsonlTraceRecorder(directory, context=origin.payload)
    recorder.finish(recorder.start_run("what is a tent?"))


@given("a ttl project with a recorded run")  # noqa: V103
def project_with_run(ctx):
    _record(sessions.trace_directory(ctx["root"] / "a.ttl"))


@given(parsers.parse('the session is on the SPARQL endpoint "{url}"'))  # noqa: V103
def on_endpoint(ctx, url):
    _on_endpoint(url)


@given("a query run is recorded")  # noqa: V103
@when("a query run is recorded")  # noqa: V103
def run_recorded(ctx):
    _record(sessions.trace_directory(None))


@when(parsers.parse('the session moves to the SPARQL endpoint "{url}"'))  # noqa: V103
def moves_to(ctx, url):
    _on_endpoint(url)


@then("the file project still lists one run")  # noqa: V103
def file_lists_one(ctx):
    assert len(sessions.sessions_for_project(ctx["root"])) == 1


@then("the endpoint's own folder lists one run")  # noqa: V103
def endpoint_lists_one(ctx):
    assert len(sessions.sessions_for_project(session_home(None))) == 1


@then("the endpoint's own folder lists no run")  # noqa: V103
def endpoint_lists_none(ctx):
    assert sessions.sessions_for_project(session_home(None)) == []


def _graph_source(ctx) -> dict:
    (found,) = sessions.sessions_for_project(session_home(None))
    first = found.path.read_text().splitlines()[0]
    return json.loads(first)["payload"]["graph_source"]


@then(parsers.parse('the run says it asked the endpoint "{url}"'))  # noqa: V103
def says_endpoint(ctx, url):
    source = _graph_source(ctx)
    assert (source["kind"], source["endpoint"]) == ("sparql_endpoint", url)


@then("the run says when the graph was fetched and loaded")  # noqa: V103
def says_times(ctx):
    source = _graph_source(ctx)
    assert source["fetched_at"] == FETCHED.isoformat() and source["loaded_at"]

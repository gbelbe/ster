"""Where the graph in the session came from, and the traces that must not mix across graphs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ster import endpoint_cache as cache
from ster import graph_origin as origin
from ster import sparql_endpoint as ep
from ster.plugins.query_trace import sessions as trace_sessions
from ster.plugins.query_trace.sessions import sessions_for_project
from ster.project import session_home
from ster.query_trace import JsonlTraceRecorder
from tests.support.fake_endpoint import FakeEndpoint

URL = "https://a.example/sparql"
FETCHED = datetime(2026, 10, 11, 9, 0, tzinfo=UTC)
LOADED = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
TRIPLES = 4000
LIMIT = 20_000


def _origin(key="k1", **kwargs):
    scope = origin.EndpointScope(URL, kwargs.pop("graph", None), False, key)
    values = {
        "scope": scope,
        "fetched_at": FETCHED,
        "loaded_at": LOADED,
        "triples": TRIPLES,
        "truncated": False,
        "limit": LIMIT,
        "loaded_from": "endpoint",
    }
    return origin.GraphOrigin(**{**values, **kwargs})


@pytest.fixture(autouse=True)  # noqa: V103
def _isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "endpoints")
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    yield
    origin.set_origin(None)


# ── what the origin says ──────────────────────────────────────────────────────


def test_a_session_with_no_endpoint_is_a_file_graph():
    assert origin.payload() == {"graph_source": {"kind": "file"}}


def test_an_endpoint_origin_names_its_endpoint_and_times():
    origin.set_origin(_origin(graph="https://example.org/g", truncated=True))

    source = origin.payload()["graph_source"]

    assert source == {
        "kind": "sparql_endpoint",
        "endpoint": URL,
        "graph": "https://example.org/g",
        "custom_query": False,
        "key": "k1",
        "fetched_at": "2026-10-11T09:00:00+00:00",
        "loaded_at": "2026-10-13T12:00:00+00:00",
        "triples": TRIPLES,
        "truncated": True,
        "limit": LIMIT,
        "loaded_from": "endpoint",
    }


def test_clearing_the_origin_goes_back_to_a_file_graph():
    origin.set_origin(_origin())
    origin.set_origin(None)

    assert origin.current() is None and origin.payload()["graph_source"]["kind"] == "file"


# ── where the session keeps its traces ────────────────────────────────────────


def test_a_file_session_keeps_its_home_beside_the_file(tmp_path):
    (tmp_path / "data").mkdir()

    assert session_home(tmp_path / "data" / "a.ttl") == tmp_path / "data"


def test_an_endpoint_session_has_a_home_of_its_own(tmp_path):
    origin.set_origin(_origin("k1"))

    assert session_home(None) == tmp_path / ".ster" / "endpoints" / "k1"


def test_two_endpoints_never_share_a_home():
    origin.set_origin(_origin("k1"))
    first = session_home(None)
    origin.set_origin(_origin("k2"))

    assert session_home(None) != first


def test_a_session_with_neither_file_nor_endpoint_keeps_the_current_folder(tmp_path):
    assert session_home(None) == tmp_path


def test_a_file_session_ignores_a_leftover_endpoint_origin(tmp_path):
    origin.set_origin(_origin())

    assert session_home(tmp_path / "a.ttl") == tmp_path


def test_trace_directory_of_an_endpoint_session_is_inside_its_home(tmp_path):
    origin.set_origin(_origin("k1"))

    assert trace_sessions.trace_directory(None) == (
        tmp_path / ".ster" / "endpoints" / "k1" / ".ster" / "query-traces"
    )


def test_trace_directory_of_a_file_session_is_its_projects(tmp_path):
    assert trace_sessions.trace_directory(tmp_path / "a.ttl") == (
        tmp_path / ".ster" / "query-traces"
    )


def test_trace_directory_is_none_when_nothing_names_a_graph():
    assert trace_sessions.trace_directory(None) is None


# ── what a trace records about its graph ──────────────────────────────────────


def _run(directory: Path, question: str = "q") -> None:
    recorder = JsonlTraceRecorder(directory, context=origin.payload)
    recorder.finish(recorder.start_run(question))


def test_a_run_records_the_graph_it_asked(tmp_path):
    origin.set_origin(_origin())
    _run(tmp_path / "traces")

    (journal,) = (tmp_path / "traces").rglob("run-*.jsonl")
    first = journal.read_text().splitlines()[0]

    assert '"graph_source"' in first and URL in first and '"sparql_endpoint"' in first


def test_a_run_follows_the_graph_as_it_changes(tmp_path):
    recorder = JsonlTraceRecorder(tmp_path / "traces", context=origin.payload)
    origin.set_origin(_origin(loaded_from="saved copy"))
    recorder.start_run("one")
    origin.set_origin(_origin(loaded_from="endpoint"))
    recorder.start_run("two")

    text = "\n".join(p.read_text() for p in (tmp_path / "traces").rglob("run-*.jsonl"))

    assert "saved copy" in text and '"loaded_from": "endpoint"' in text.replace('\\"', '"')


def test_a_recorder_without_context_writes_no_graph_source(tmp_path):
    recorder = JsonlTraceRecorder(tmp_path / "traces")
    recorder.start_run("q")

    assert "graph_source" not in next((tmp_path / "traces").rglob("run-*.jsonl")).read_text()


def test_an_endpoint_run_never_appears_in_a_file_projects_list_regression(tmp_path):
    # Root cause: an endpoint session has no file, so its traces went to <cwd>/.ster/query-traces,
    # the folder of any file project in that cwd, and the two graphs' runs were listed together.
    origin.set_origin(_origin("k1"))
    _run(trace_sessions.trace_directory(None))

    assert sessions_for_project(tmp_path) == []
    assert len(sessions_for_project(session_home(None))) == 1


def test_two_endpoints_runs_stay_apart(tmp_path):
    for key in ("k1", "k2"):
        origin.set_origin(_origin(key))
        _run(trace_sessions.trace_directory(None))

    origin.set_origin(_origin("k1"))
    assert len(sessions_for_project(session_home(None))) == 1


# ── the loader sets the origin ────────────────────────────────────────────────


@pytest.fixture
def serve():
    servers: list[FakeEndpoint] = []

    def start():
        servers.append(FakeEndpoint())
        return servers[-1]

    yield start
    for server in servers:
        server.close()


def test_the_tui_loader_records_where_the_graph_came_from(serve):
    server = serve()
    source = ep.EndpointSource(server.url, limit=LIMIT)

    ep.loader_for(source)(None)

    current = origin.current()
    assert current is not None
    assert (current.endpoint, current.loaded_from, current.limit) == (
        server.url,
        "endpoint",
        LIMIT,
    )
    assert current.key == cache.key_for(server.url, None, None)
    assert current.triples > 0 and abs(current.loaded_at - datetime.now(UTC)) < timedelta(minutes=1)


def test_a_saved_copy_load_says_so_and_keeps_the_copys_time(serve):
    server = serve()
    ep.load(ep.EndpointSource(server.url))
    source = ep.EndpointSource(server.url)
    copy = ep.saved_copy(source)

    ep.loader_for(ep.EndpointSource(server.url, saved=copy))(None)

    current = origin.current()
    assert current is not None
    assert current.loaded_from == "saved copy" and current.fetched_at == copy.fetched_at


def test_a_refetch_updates_the_origin(serve):
    server = serve()
    ep.load(ep.EndpointSource(server.url))
    source = ep.EndpointSource(server.url)
    load = ep.loader_for(ep.EndpointSource(server.url, saved=ep.saved_copy(source)))
    load(None)
    load(None)  # R

    current = origin.current()
    assert current is not None and current.loaded_from == "endpoint"


# ── a server follows the session's graph ──────────────────────────────────────


@pytest.fixture
def recording(monkeypatch):
    """Make follow_setting's choice visible, with the MCP plugin on and no environment override."""
    from ster import plugins
    from ster import query_trace as qt

    chosen: dict = {}
    monkeypatch.delenv("STER_QUERY_TRACE", raising=False)
    monkeypatch.setattr(plugins, "is_enabled", lambda _plugin: True)
    monkeypatch.setattr(
        qt,
        "configure",
        lambda enabled, directory=None, context=None: chosen.update(
            enabled=enabled, directory=directory, context=context
        ),
    )
    return chosen


def test_a_server_for_an_endpoint_records_in_the_endpoints_folder(tmp_path, recording):
    from ster.plugins.query_trace import follow_setting

    origin.set_origin(_origin("k1"))

    follow_setting(None)

    assert recording["directory"] == str(
        tmp_path / ".ster" / "endpoints" / "k1" / ".ster" / "query-traces"
    )
    assert recording["context"]()["graph_source"]["endpoint"] == URL


def test_a_server_for_a_file_records_beside_the_file(tmp_path, recording):
    from ster.plugins.query_trace import follow_setting

    follow_setting(tmp_path / "a.ttl")

    assert recording["directory"] == str(tmp_path / ".ster" / "query-traces")


def test_a_server_with_no_graph_records_nothing(recording):
    from ster.plugins.query_trace import follow_setting

    follow_setting(None)

    assert recording == {}

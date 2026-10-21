"""The overview of a live session: what its schema holds, and no claim about what it never measured."""

from __future__ import annotations

import pytest

from ster import mcp_context
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests._fake_endpoint import FakeEndpoint, paged_reply
from tests.unit.test_live_session import INDIVIDUALS, SCHEMA_TTL, _endpoint_answering

SCHEMA_CLASSES, SCHEMA_PROPERTIES = 2, 1  # what SCHEMA_TTL declares


@pytest.fixture
def live():
    servers: list[FakeEndpoint] = []

    def start(server: FakeEndpoint | None = None):
        servers.append(server or _endpoint_answering())
        snapshot = ep.load(EndpointSource(servers[-1].url, live=True))
        return servers[-1], snapshot.taxonomy

    yield start
    for each in servers:
        each.close()


def _construct_fails() -> FakeEndpoint:
    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 500, "text/plain", b"cannot unfold the construct"
        return paged_reply(["s"], INDIVIDUALS)(query)

    return FakeEndpoint(reply, threaded=True)


def test_live_overview_says_mode_live(live):
    _server, taxonomy = live()

    assert mcp_context.overview(taxonomy)["mode"] == "live"


def test_live_overview_sends_no_request(live):
    server, taxonomy = live()
    sent = len(server.requests)

    mcp_context.overview(taxonomy)

    assert len(server.requests) == sent


def test_live_overview_individuals_and_triples_are_unknown_not_zero(live):
    _server, taxonomy = live()

    overview = mcp_context.overview(taxonomy)

    assert overview["counts"]["individuals"] is None
    assert overview["graph"] == {"triples": None, "fingerprint": None}
    assert overview["not_measured"] == [
        "counts.individuals",
        "graph.triples",
        "graph.fingerprint",
    ]


def test_live_overview_counts_the_schema_it_holds(live):
    _server, taxonomy = live()

    counts = mcp_context.overview(taxonomy)["counts"]

    assert counts["classes"] == SCHEMA_CLASSES
    assert counts["properties"] == SCHEMA_PROPERTIES


def test_live_overview_of_a_complete_schema_is_complete(live):
    _server, taxonomy = live()

    schema = mcp_context.overview(taxonomy)["schema"]

    assert schema["complete"] is True
    assert schema["missing"] == []
    assert "message" not in schema


def test_live_overview_with_unreadable_schema_is_marked_incomplete(live):
    _server, taxonomy = live(_construct_fails())

    schema = mcp_context.overview(taxonomy)["schema"]

    assert schema["complete"] is False
    assert schema["read"] == []
    assert "none of it was" in schema["message"]


def test_live_overview_names_the_missing_parts(live):
    _server, taxonomy = live(_construct_fails())

    schema = mcp_context.overview(taxonomy)["schema"]

    assert {m["part"] for m in schema["missing"]} >= {"the OWL classes", "the other properties"}
    assert all("cannot unfold" in m["reason"] for m in schema["missing"])


def test_live_overview_never_presents_zero_counts_as_the_endpoints_content(live):
    _server, taxonomy = live(_construct_fails())

    overview = mcp_context.overview(taxonomy)

    assert overview["counts"]["classes"] == 0
    assert "a zero is not a measure of the endpoint" in overview["schema"]["message"]


def test_a_session_with_no_schema_status_says_it_does_not_know():
    from ster.graph_overview import _schema_report  # noqa: PLC0415

    assert _schema_report(None) == {"complete": None, "read": [], "missing": []}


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

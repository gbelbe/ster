"""The schema of a live endpoint is asked term by term, light questions first, within one budget of time."""

from __future__ import annotations

import threading
import time

import pytest
from rdflib.namespace import OWL, RDF

from ster import live_schema
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests._fake_endpoint import FakeEndpoint
from tests.unit.test_live_session import SCHEMA_TTL

SLOW = 0.8
BRIEF_BUDGET = 0.4
BLANK_NODES_KEPT_APART = 2  # one per document merged


def _kind_of(query: str) -> str:
    for term in (RDF.Property, OWL.Class, OWL.ObjectProperty):
        if f"<{term}>" in query:
            return str(term)
    return ""


def _serve(reply=None, *, slow_for=(), refuse_for=(), tracker=None) -> FakeEndpoint:
    """An endpoint answering every part with the schema, but slow or refusing for the kinds named."""
    lock = threading.Lock()

    def answer(query: str):
        kind = _kind_of(query)
        if tracker is not None:
            with lock:
                tracker["inflight"] += 1
                tracker["peak"] = max(tracker["peak"], tracker["inflight"])
        try:
            if kind in slow_for:
                time.sleep(SLOW)
            if kind in refuse_for:
                return 401, "text/plain", b"no"
            return 200, "text/turtle", SCHEMA_TTL
        finally:
            if tracker is not None:
                with lock:
                    tracker["inflight"] -= 1

    return FakeEndpoint(reply or answer, threaded=True)


@pytest.fixture
def served():
    servers: list[FakeEndpoint] = []

    def start(**options) -> FakeEndpoint:
        servers.append(_serve(**options))
        return servers[-1]

    yield start
    for each in servers:
        each.close()


def _live(url: str) -> EndpointSource:
    return EndpointSource(url, live=True)


def test_the_light_questions_come_first_and_rdf_property_last():
    names = [part.name for part in live_schema.schema_parts()]

    assert names[0] == "the ontology header"
    assert names[-1] == "the other properties"


def test_no_more_parts_are_in_flight_than_the_workers_allow(served):
    tracker = {"inflight": 0, "peak": 0}
    server = served(slow_for=[str(OWL.Class), str(OWL.ObjectProperty)], tracker=tracker)

    ep.load(_live(server.url))

    assert 1 < tracker["peak"] <= live_schema.PART_WORKERS


def test_a_part_that_never_answers_in_time_leaves_the_others_in_the_model(served, monkeypatch):
    monkeypatch.setattr(live_schema, "SCHEMA_BUDGET_S", BRIEF_BUDGET)
    server = served(slow_for=[str(OWL.ObjectProperty)])

    snapshot = ep.load(_live(server.url))

    status = snapshot.taxonomy._ster_live_schema
    assert "the object properties" in dict(status.missing)
    assert "the OWL classes" in status.read
    assert snapshot.taxonomy.owl_classes


def test_the_missing_parts_are_named_in_the_note(served, monkeypatch):
    monkeypatch.setattr(live_schema, "SCHEMA_BUDGET_S", BRIEF_BUDGET)
    server = served(slow_for=[str(OWL.ObjectProperty)])

    snapshot = ep.load(_live(server.url))

    assert snapshot.note is not None
    assert "the object properties" in snapshot.note
    assert "did not answer within" in snapshot.note


def test_parts_that_fail_for_the_same_reason_are_named_together():
    status = live_schema.SchemaStatus(("a",), (("b", "boom"), ("c", "boom"), ("d", "other")))

    assert status.note() == "b, c: boom; d: other"


def test_a_complete_schema_has_no_note():
    assert live_schema.SchemaStatus(("a", "b")).note() is None
    assert live_schema.SchemaStatus(("a",)).complete is True


def test_a_refused_login_on_any_part_stops_the_session(served):
    server = served(refuse_for=[str(OWL.DatatypeProperty), str(RDF.Property)])
    server.reply = lambda query: (
        (401, "text/plain", b"no")
        if f"<{RDF.Property}>" in query
        else (200, "text/turtle", SCHEMA_TTL)
    )

    with pytest.raises(ep.EndpointAuthError):
        ep.load(_live(server.url))


def test_every_part_failing_reads_as_an_unreadable_schema(served):
    server = served()
    server.reply = (500, "text/plain", b"cannot unfold")

    snapshot = ep.load(_live(server.url))

    assert snapshot.empty
    assert snapshot.note is not None
    assert "cannot unfold" in snapshot.note
    assert snapshot.taxonomy._ster_live_schema.read == ()


def test_a_part_that_starts_with_no_time_left_is_not_asked_and_says_so(served):
    server = served()
    part = live_schema.schema_parts()[0]

    data, error = live_schema._ask(_live(server.url), part, time.monotonic() - 1)

    assert data is None
    assert "was not asked" in str(error)
    assert server.requests == []


def test_the_remaining_time_is_given_to_a_part_as_a_short_round_number(served, monkeypatch):
    seen: list[float] = []
    real = ep.fetch

    def spy(source, progress=None, *, query=None):
        seen.append(source.timeout)
        return real(source, progress, query=query)

    monkeypatch.setattr(ep, "fetch", spy)
    server = served()

    ep.load(_live(server.url))

    assert all(wait == round(wait, 1) for wait in seen)


def test_the_blank_nodes_of_two_parts_are_never_the_same_node():
    first = b'@prefix ex: <https://e/> . ex:a ex:p [ ex:q "one" ] .\n'
    second = b'@prefix ex: <https://e/> . ex:b ex:p [ ex:q "two" ] .\n'

    merged = live_schema.merge_turtle([first, second])

    from rdflib import BNode, Graph  # noqa: PLC0415

    graph = Graph().parse(data=merged, format="turtle")
    assert len({o for _s, _p, o in graph if isinstance(o, BNode)}) == BLANK_NODES_KEPT_APART

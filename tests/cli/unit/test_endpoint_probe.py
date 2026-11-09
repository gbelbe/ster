"""Asking an endpoint about itself, estimating what reading it costs, and choosing how much of it to read."""

from __future__ import annotations

import json
import time

import pytest

from ster import endpoint_probe as probe_mod
from ster.cli import _endpoint_plan as plan
from ster.endpoint_probe import (
    EndpointInfo,
    available_memory,
    check_connection,
    estimate,
    full_offer,
    human_bytes,
    human_seconds,
    limit_for_seconds,
    max_triples_for_memory,
    offer,
    ping,
    preview_offer,
    probe,
)
from ster.sparql_endpoint import EndpointError, EndpointSource
from tests.support.fake_endpoint import DEAD_ENDPOINT, FakeEndpoint

GB = 1024**3
JSON = "application/sparql-results+json"
MEASURED = 228_761  # triples on the endpoint the estimates were measured on
PREVIEW = probe_mod.PREVIEW_TRIPLES
SAVED = 100_000  # the limit remembered from an earlier open
SMALL, ONE_THOUSAND, IN_GRAPH = 300, 1000, 900
FEW = 5
READ_PROMPTS = 2  # the menu asks again once
SECONDS_BETWEEN = (30, 40)  # measured: 35 s


def _rows(*rows: dict[str, str]) -> bytes:
    return json.dumps(
        {"results": {"bindings": [{k: {"value": v} for k, v in r.items()} for r in rows]}}
    ).encode()


def _endpoint(total: str | None = "228761", graphs=()):
    """An endpoint that counts its triples and lists its named graphs."""

    def reply(query: str):
        if "GRAPH ?g" in query:
            return 200, JSON, _rows(*({"g": g, "n": str(n)} for g, n in graphs))
        return 200, JSON, _rows({"n": total}) if total is not None else _rows()

    return FakeEndpoint(reply)


@pytest.fixture
def fake():
    made: list[FakeEndpoint] = []

    def start(*args, **kwargs):
        made.append(_endpoint(*args, **kwargs))
        return made[-1]

    yield start
    for each in made:
        each.close()


# ── the probe ─────────────────────────────────────────────────────────────────


def test_the_probe_reports_the_triple_count(fake):
    info = probe(EndpointSource(url=fake().url))
    assert info.triples == MEASURED
    assert info.graphs == ()


def test_the_probe_lists_named_graphs_biggest_first(fake):
    graphs = (("https://e/g1", 900), ("https://e/g2", 100))
    info = probe(EndpointSource(url=fake(graphs=graphs).url))
    assert info.graphs == graphs


def test_the_probe_counts_inside_the_named_graph_asked_for(fake):
    endpoint = fake()
    probe(EndpointSource(url=endpoint.url, graph="https://e/g1"))
    assert "GRAPH <https://e/g1>" in endpoint.requests[0]["query"]


def test_a_custom_query_has_no_size_to_ask_for(fake):
    endpoint = fake()
    info = probe(
        EndpointSource(url=endpoint.url, query="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }")
    )
    assert info.triples is None
    assert endpoint.requests == []


def test_an_unreachable_endpoint_raises_like_a_read_would():
    with pytest.raises(EndpointError):
        probe(EndpointSource(url=DEAD_ENDPOINT))


def test_an_endpoint_that_does_not_answer_a_count_has_an_unknown_size_not_a_failure():
    """Some endpoints only answer CONSTRUCT, or not in JSON: reading them can still work."""
    html = FakeEndpoint((200, "text/html", b"<html>login</html>"))
    try:
        info = probe(EndpointSource(url=html.url))
    finally:
        html.close()
    assert info.triples is None
    assert any("size is unknown" in note for note in info.notes)


def test_a_refusal_from_the_endpoint_is_still_an_error():
    refused = FakeEndpoint((403, "text/plain", b"no"))
    try:
        with pytest.raises(EndpointError):
            probe(EndpointSource(url=refused.url))
    finally:
        refused.close()


def test_a_missing_count_is_unknown_not_an_error(fake):
    info = probe(EndpointSource(url=fake(total=None).url))
    assert info.triples is None
    assert any("usable triple count" in note for note in info.notes)


def test_a_graph_listing_the_endpoint_refuses_is_a_note_not_a_failure():
    def reply(query: str):
        return (
            (500, "text/plain", b"too heavy")
            if "GRAPH ?g" in query
            else (200, JSON, _rows({"n": "5"}))
        )

    endpoint = FakeEndpoint(reply)
    try:
        info = probe(EndpointSource(url=endpoint.url))
    finally:
        endpoint.close()
    assert info.triples == FEW
    assert info.graphs == ()
    assert any("named graphs could not be listed" in note for note in info.notes)


# ── what it costs ─────────────────────────────────────────────────────────────


def test_the_estimate_matches_what_was_measured():
    cost = estimate(MEASURED)
    assert SECONDS_BETWEEN[0] <= cost.seconds <= SECONDS_BETWEEN[1]
    assert 0.9 * GB <= cost.memory_bytes <= 1.3 * GB  # measured: 1.03 GB
    assert estimate(50_000).memory_bytes < estimate(MEASURED).memory_bytes


def test_a_machine_with_less_room_fits_fewer_triples():
    assert max_triples_for_memory(4 * GB) > max_triples_for_memory(2 * GB) > 0
    assert max_triples_for_memory(10 * 1024**2) == 0  # nothing fits in 10 MB


def test_a_time_budget_gives_a_limit_that_grows_with_it():
    assert limit_for_seconds(60) > limit_for_seconds(10) > 0
    assert limit_for_seconds(0) == 1  # never zero
    assert estimate(limit_for_seconds(60)).seconds == pytest.approx(60, abs=1)


def test_an_offer_fits_when_it_stays_within_the_safe_share_of_free_memory():
    assert offer(100_000, 4 * GB).fits is True
    assert offer(5_000_000, 4 * GB).fits is False
    assert offer(5_000_000, None).fits is True  # memory unknown: nothing to refuse on


def test_the_preview_is_small_and_never_larger_than_the_graph():
    assert preview_offer(EndpointInfo(MEASURED), GB * 4).limit == probe_mod.PREVIEW_TRIPLES
    assert preview_offer(EndpointInfo(SMALL), GB * 4).limit == SMALL
    assert preview_offer(EndpointInfo(None), GB * 4).limit == probe_mod.PREVIEW_TRIPLES


def test_everything_is_offered_only_when_the_size_is_known():
    assert full_offer(EndpointInfo(None), None) is None
    assert full_offer(EndpointInfo(0), None) is None
    assert full_offer(EndpointInfo(ONE_THOUSAND), None).limit == ONE_THOUSAND


def test_numbers_are_said_in_words():
    assert human_bytes(300 * 1024**2) == "300 MB"
    assert human_bytes(1.5 * GB) == "1.5 GB"
    assert human_seconds(3) == "~5 s"
    assert human_seconds(36) == "~35 s"
    assert human_seconds(180) == "~3 min"


# ── what the machine has ──────────────────────────────────────────────────────


def test_available_memory_is_a_positive_number_or_unknown():
    value = available_memory()
    assert value is None or value > 0


def test_an_unreadable_platform_probe_means_unknown(monkeypatch):
    monkeypatch.setattr(probe_mod.sys, "platform", "linux")
    monkeypatch.setattr(
        probe_mod, "_linux_available", lambda: (_ for _ in ()).throw(OSError("no /proc"))
    )
    assert available_memory() is None


# ── choosing ──────────────────────────────────────────────────────────────────


def _answers(*given: str):
    queue = list(given)
    asked: list[str] = []

    def ask(question, **_kw):
        asked.append(question)
        return queue.pop(0)

    ask.asked = asked  # type: ignore[attr-defined]
    return ask


INFO = EndpointInfo(MEASURED)


def test_everything_is_the_default_when_it_fits_and_loads_quickly():
    ask = _answers("all")
    assert plan.choose_limit(INFO, 8 * GB, ask, saved=SAVED) == MEASURED


def test_the_preview_is_chosen_with_one_word():
    assert plan.choose_limit(INFO, 8 * GB, _answers("preview"), saved=SAVED) == PREVIEW


def test_a_time_budget_chooses_the_limit():
    limit = plan.choose_limit(INFO, 8 * GB, _answers("time", "30"), saved=SAVED)
    assert limit == limit_for_seconds(30)


def test_a_time_budget_longer_than_the_graph_needs_reads_the_whole_graph():
    assert plan.choose_limit(INFO, 8 * GB, _answers("time", "3600"), saved=SAVED) == MEASURED


def test_a_time_budget_is_held_back_to_what_memory_allows():
    available = 600 * 1024**2
    limit = plan.choose_limit(INFO, available, _answers("time", "3600"), saved=SAVED)
    assert limit == max_triples_for_memory(available)


def test_a_number_that_does_not_fit_is_refused_and_asked_again():
    ask = _answers("limit", "5000000", "preview")
    assert plan.choose_limit(EndpointInfo(None), 2 * GB, ask, saved=SAVED) == PREVIEW
    assert ask.asked.count("Read") == READ_PROMPTS


def test_a_number_the_graph_does_not_have_is_capped_to_what_it_has():
    assert plan.choose_limit(INFO, 8 * GB, _answers("limit", "9,999,999"), saved=1) == MEASURED


@pytest.mark.parametrize("bad", ["many", "0", "-5"])
def test_a_bad_number_asks_again(bad):
    assert plan.choose_limit(INFO, 8 * GB, _answers("limit", bad, "preview"), saved=1) == PREVIEW


def test_an_unknown_size_offers_no_everything():
    shown: list[str] = []
    ask = lambda q, choices=None, **kw: shown.extend(choices or []) or "preview"  # noqa: E731
    plan.choose_limit(EndpointInfo(None), 8 * GB, ask, saved=1)
    assert "all" not in shown and {"preview", "time", "limit"} <= set(shown)


def test_everything_is_not_the_default_when_it_would_not_fit():
    seen: dict = {}

    def ask(_q, choices=None, default=None, **_kw):
        seen["default"] = default
        return "preview"

    plan.choose_limit(INFO, 500 * 1024**2, ask, saved=1)
    assert seen["default"] == "preview"


# ── the guard on an explicit --limit ──────────────────────────────────────────


def test_a_limit_that_fits_is_not_checked_against_the_endpoint(fake, monkeypatch):
    endpoint = fake()
    monkeypatch.setattr(plan, "available_memory", lambda: 8 * GB)
    plan.ensure_fits(EndpointSource(url=endpoint.url, limit=100_000))
    assert endpoint.requests == []


def test_a_huge_limit_on_a_small_endpoint_is_let_through(fake, monkeypatch):
    monkeypatch.setattr(plan, "available_memory", lambda: 2 * GB)
    plan.ensure_fits(EndpointSource(url=fake(total="1200").url, limit=50_000_000))


def test_a_limit_the_endpoint_can_really_fill_is_refused_with_the_number_that_fits(
    fake, monkeypatch
):
    monkeypatch.setattr(plan, "available_memory", lambda: 2 * GB)
    with pytest.raises(EndpointError) as caught:
        plan.ensure_fits(EndpointSource(url=fake(total="50000000").url, limit=50_000_000))
    assert f"{max_triples_for_memory(2 * GB):,}" in str(caught.value)
    assert "--limit" in str(caught.value)


def test_nothing_is_refused_when_the_machines_memory_is_unknown(fake, monkeypatch):
    monkeypatch.setattr(plan, "available_memory", lambda: None)
    plan.ensure_fits(EndpointSource(url=fake().url, limit=50_000_000))


def test_a_custom_query_is_never_refused_on_size(fake, monkeypatch):
    monkeypatch.setattr(plan, "available_memory", lambda: 100 * 1024**2)
    query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
    plan.ensure_fits(EndpointSource(url=fake().url, query=query, limit=50_000_000))


def test_an_unreachable_endpoint_is_left_to_the_read_to_report(monkeypatch):
    monkeypatch.setattr(plan, "available_memory", lambda: 100 * 1024**2)
    plan.ensure_fits(EndpointSource(url=DEAD_ENDPOINT, limit=50_000_000))


# ── saying it ─────────────────────────────────────────────────────────────────


def test_the_summary_names_the_size_and_the_biggest_graphs():
    info = EndpointInfo(1000, graphs=(("https://e/g1", 900), ("https://e/g2", 100)))
    text = "\n".join(plan.summary(EndpointSource(url="https://e.example/sparql"), info))
    assert "1,000 triples in the default graph" in text
    assert "https://e/g1" in text and "900" in text


def test_the_summary_says_when_there_are_no_named_graphs_or_the_size_is_unknown():
    source = EndpointSource(url="https://e.example/sparql")
    assert "no named graphs" in "\n".join(plan.summary(source, EndpointInfo(5)))
    assert "size unknown" in "\n".join(plan.summary(source, EndpointInfo(None)))


def test_a_named_graph_is_sized_from_the_listing():
    info = EndpointInfo(ONE_THOUSAND, graphs=(("https://e/g1", IN_GRAPH),))
    source, scope = plan.graph_scope(
        EndpointSource(url="https://e.example/sparql"), info, "https://e/g1"
    )
    assert source.graph == "https://e/g1"
    assert scope.triples == IN_GRAPH
    assert plan.graph_scope(source, info, "https://e/other")[1].triples is None


# ── the connection check: one question, whatever the size ─────────────────────


def _asking(boolean: bool) -> FakeEndpoint:
    return FakeEndpoint((200, JSON, json.dumps({"head": {}, "boolean": boolean}).encode()))


def _check(endpoint: FakeEndpoint, **kwargs):
    try:
        return check_connection(EndpointSource(url=endpoint.url), **kwargs)
    finally:
        endpoint.close()


def test_check_connection_true_when_graph_has_a_triple():
    assert _check(_asking(True)).has_data is True


def test_check_connection_false_when_graph_is_empty():
    assert _check(_asking(False)).has_data is False


def test_check_connection_sends_one_ask_query_and_no_count():
    endpoint = _asking(True)
    _check(endpoint)
    assert [r["query"] for r in endpoint.requests] == ["ASK { ?s ?p ?o }"]


def test_check_connection_auth_error_propagates():
    with pytest.raises(EndpointError):
        _check(FakeEndpoint((401, "text/plain", b"unauthorized")))


def test_check_connection_unreachable_propagates():
    with pytest.raises(EndpointError):
        check_connection(EndpointSource(url=DEAD_ENDPOINT))


def test_check_connection_timeout_is_reported_not_raised():
    def slow(_query: str):
        time.sleep(0.6)
        return 200, JSON, b'{"head": {}, "boolean": true}'

    connection = _check(FakeEndpoint(slow), timeout=0.2)
    assert connection.has_data is None
    assert "did not answer within" in (connection.note or "")


def test_check_connection_an_answer_that_is_not_sparql_results_is_not_a_failure():
    """Some endpoints only answer CONSTRUCT: a copy can still be read."""
    connection = _check(FakeEndpoint((200, "text/html", b"<html>login</html>")))
    assert connection.has_data is None
    assert connection.note


def test_connection_line_names_the_login_and_the_outcome():
    source = EndpointSource(url="https://e.example/sparql", login="registry")
    from ster.endpoint_probe import Connection

    assert "as registry" in plan.connection_line(source, Connection(True))
    assert "empty" in plan.connection_line(source, Connection(False))
    assert "slow" in plan.connection_line(source, Connection(None, "slow"))


# ── the ping: is anything there, without reading any data ─────────────────────


def test_ping_asks_a_question_that_reads_no_data():
    endpoint = _asking(True)
    try:
        ping(EndpointSource(url=endpoint.url))
    finally:
        endpoint.close()

    assert [r["query"] for r in endpoint.requests] == ["ASK {}"]


def test_ping_lets_a_slow_endpoint_through():
    def slow(_query: str):
        time.sleep(0.6)
        return 200, JSON, b'{"head": {}, "boolean": true}'

    endpoint = FakeEndpoint(slow)
    try:
        assert ping(EndpointSource(url=endpoint.url), timeout=0.2) is None
    finally:
        endpoint.close()


def test_ping_lets_an_endpoint_through_that_does_not_answer_in_sparql_results():
    endpoint = FakeEndpoint((200, "text/html", b"<html>welcome</html>"))
    try:
        assert ping(EndpointSource(url=endpoint.url)) is None
    finally:
        endpoint.close()


def test_ping_raises_when_nothing_can_be_reached():
    with pytest.raises(EndpointError):
        ping(EndpointSource(url=DEAD_ENDPOINT))


def test_ping_raises_when_the_login_is_refused():
    endpoint = FakeEndpoint((401, "text/plain", b"unauthorized"))
    try:
        with pytest.raises(EndpointError):
            ping(EndpointSource(url=endpoint.url))
    finally:
        endpoint.close()

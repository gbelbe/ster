"""A source that asks the endpoint instead of holding a copy: one page, one spare row, no total."""

from __future__ import annotations

import pytest

from ster import graph_source, live_source, live_watch
from ster import sparql_endpoint as ep
from ster.graph_source import LocalSource
from ster.live_source import LIVE_ENDPOINT_ATTRIBUTE, LiveSource, attach_live_endpoint
from ster.model import Taxonomy
from ster.query_shaping import Window
from ster.sources import source_of
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.live_waits import short_live_waits

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

COLUMNS = ["s", "label"]
TOTAL = 60
ROWS = [[f"https://example.org/zoo#E{i}", f"E{i}"] for i in range(TOTAL)]
PAGE = 25
LISTING = "SELECT ?s ?label WHERE { ?s ?p ?label } ORDER BY ?s"
SHORT_DEADLINE_S = 0.3
SLOW_ANSWER_S = 1.5
SMALL_CAP = 5
A_MINUTE_S = 60.0
OWN_LIMIT = 10


@pytest.fixture
def endpoint():
    servers: list[FakeEndpoint] = []

    def start(reply=None) -> FakeEndpoint:
        server = FakeEndpoint(reply or paged_reply(COLUMNS, ROWS))
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


def _live(server: FakeEndpoint, **options) -> LiveSource:
    return LiveSource(EndpointSource(server.url, **options))


def test_a_page_comes_back_with_the_columns_and_a_spare_row_says_there_is_more(endpoint):
    answer = _live(endpoint()).run(LISTING, Window(PAGE, 0), None)

    assert answer.result.columns == COLUMNS
    assert answer.page.rows == ROWS[:PAGE]
    assert answer.page.has_more is True


def test_the_endpoint_is_asked_for_the_page_and_one_row_more(endpoint):
    server = endpoint()

    _live(server).run(LISTING, Window(PAGE, 0), None)

    assert server.requests[0]["query"] == LISTING + f" LIMIT {PAGE + 1}"


def test_the_next_page_is_asked_for_with_an_offset(endpoint):
    server = endpoint()

    answer = _live(server).run(LISTING, Window(PAGE, PAGE), None)

    assert server.requests[0]["query"] == LISTING + f" LIMIT {PAGE + 1} OFFSET {PAGE}"
    assert answer.page.rows == ROWS[PAGE : 2 * PAGE]
    assert answer.page.offset == PAGE


def test_the_last_page_says_nothing_more_exists(endpoint):
    answer = _live(endpoint()).run(LISTING, Window(PAGE, 2 * PAGE), None)

    assert answer.page.rows == ROWS[2 * PAGE :]
    assert answer.page.has_more is False


def test_no_total_is_ever_claimed(endpoint):
    answer = _live(endpoint()).run(LISTING, Window(PAGE, 0), None)

    assert answer.page.total is None


def test_a_limit_the_query_wrote_is_respected(endpoint):
    answer = _live(endpoint()).run(LISTING + f" LIMIT {OWN_LIMIT}", Window(PAGE, 0), None)

    assert len(answer.page.rows) == OWN_LIMIT
    assert answer.page.has_more is False


def test_every_row_asked_for_is_held_to_a_safety_cap(endpoint, monkeypatch):
    monkeypatch.setattr(live_source, "LIVE_ROW_CAP", SMALL_CAP)
    server = endpoint()

    answer = _live(server).run(LISTING, None, None)

    assert server.requests[0]["query"] == LISTING + f" LIMIT {SMALL_CAP + 1}"
    assert len(answer.page.rows) == SMALL_CAP
    assert answer.page.has_more is True


def test_an_ask_is_sent_unchanged_and_answers_true_or_false(endpoint):
    server = endpoint()

    answer = _live(server).run("ASK { ?s ?p ?o }", Window(PAGE, 0), None)

    assert server.requests[0]["query"] == "ASK { ?s ?p ?o }"
    assert answer.result.query_type == "ASK"
    assert answer.page.rows == [["true"]]
    assert answer.page.has_more is False


def test_a_select_says_it_is_one(endpoint):
    assert _live(endpoint()).run(LISTING, Window(PAGE, 0), None).result.query_type == "SELECT"


@pytest.mark.parametrize(
    "query",
    [
        "INSERT DATA { <https://example.org/a> a <https://example.org/B> }",
        "LOAD <https://example.org/a>",
    ],
)
def test_a_query_that_is_not_a_read_is_refused_without_asking_the_endpoint(endpoint, query):
    server = endpoint()

    answer = _live(server).run(query, Window(PAGE, 0), None)

    assert "SELECT, ASK, CONSTRUCT and DESCRIBE" in answer.result.error
    assert server.requests == []
    assert answer.page.rows == []


def test_a_query_that_cannot_be_windowed_is_read_whole_and_cut_here(endpoint):
    server = endpoint()
    query = "SELECT ?s ?label WHERE { ?s ?p ?label } VALUES ?s { <https://example.org/zoo#E3> }"

    answer = _live(server).run(query, Window(2, 1), None)

    assert server.requests[0]["query"] == query
    assert answer.page.rows == ROWS[1:3]
    assert answer.page.has_more is True
    assert answer.page.total is None


def test_the_login_travels_with_the_request(endpoint):
    server = endpoint()

    _live(server, login="alice", password="s3cret").run(LISTING, Window(PAGE, 0), None)

    assert server.requests[0]["headers"]["Authorization"].startswith("Basic ")


def test_the_login_is_not_in_what_the_source_shows_of_itself(endpoint):
    source = _live(endpoint(), login="alice", password="s3cret")

    assert "s3cret" not in repr(source)


def test_an_endpoint_error_becomes_the_queries_error(endpoint):
    server = endpoint((400, "text/plain", b"Parse error at line 1"))

    answer = _live(server).run(LISTING, Window(PAGE, 0), None)

    assert "Parse error at line 1" in answer.result.error
    assert answer.result.timed_out is False
    assert answer.page.rows == []


def test_an_answer_that_is_not_sparql_results_becomes_the_queries_error(endpoint):
    server = endpoint((200, "text/html", b"<html>log in</html>"))

    answer = _live(server).run(LISTING, Window(PAGE, 0), None)

    assert "did not answer a SPARQL query" in answer.result.error


def test_an_endpoint_too_slow_is_a_timeout(endpoint, monkeypatch):
    import time

    short_live_waits(monkeypatch, SHORT_DEADLINE_S)
    server = endpoint(lambda _query: time.sleep(SLOW_ANSWER_S) or (200, "text/plain", b""))

    answer = _live(server).run(LISTING, Window(PAGE, 0), None)

    assert answer.result.timed_out is True
    assert "is saturated" in answer.result.error  # nothing answers, not even a trivial question


@pytest.mark.parametrize("callers", [None, SHORT_DEADLINE_S, 10.0])
def test_a_live_query_waits_as_long_as_the_source_does_whatever_the_caller_asked(
    endpoint, monkeypatch, callers
):
    seen: list[float] = []

    def spy(_source, _text, timeout):
        seen.append(timeout)
        return ep.RemoteAnswer(COLUMNS, [])

    monkeypatch.setattr(ep, "query", spy)

    _live(endpoint()).run(LISTING, Window(PAGE, 0), callers)

    assert seen == [live_watch.call_wait_s()]  # the full wait is patient: see ster.live_watch


def test_a_live_query_waits_a_minute():
    assert live_source.LIVE_TIMEOUT_S == A_MINUTE_S


# ── which source a session is read through ────────────────────────────────────


def test_a_session_with_an_endpoint_attached_is_read_through_it(endpoint):
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(endpoint().url))

    assert isinstance(source_of(taxonomy), LiveSource)


def test_a_session_with_no_endpoint_is_read_from_memory():
    assert isinstance(source_of(Taxonomy()), LocalSource)


def test_the_endpoint_is_kept_on_the_model_under_one_known_name(endpoint):
    taxonomy = Taxonomy()
    source = EndpointSource(endpoint().url)

    attach_live_endpoint(taxonomy, source)

    assert getattr(taxonomy, LIVE_ENDPOINT_ATTRIBUTE) is source


# ── the shape of what comes back ──────────────────────────────────────────────


def test_an_ask_the_endpoint_denies_answers_false(endpoint):
    reply = (200, "application/sparql-results+json", b'{"head": {}, "boolean": false}')

    answer = _live(endpoint(reply)).run("ASK { ?s ?p ?o }", None, None)

    assert answer.result.rows == [["false"]]
    assert answer.result.columns == ["result"]
    assert answer.page.offset == 0
    assert answer.page.total is None


def test_a_refusal_says_what_is_answered(endpoint):
    answer = _live(endpoint()).run(
        "INSERT DATA { <https://example.org/a> a <https://example.org/B> }", None, None
    )

    assert (
        answer.result.error
        == "A live endpoint answers SELECT, ASK, CONSTRUCT and DESCRIBE queries only."
    )
    assert answer.result.columns == []
    assert answer.result.rows == []
    assert answer.result.timed_out is False


def test_a_failed_answer_has_no_columns_and_no_rows(endpoint):
    answer = _live(endpoint((400, "text/plain", b"nope"))).run(LISTING, Window(PAGE, 0), None)

    assert answer.result.columns == []
    assert answer.result.rows == []


def test_the_engines_result_carries_the_fetched_rows(endpoint):
    answer = _live(endpoint()).run(LISTING, Window(PAGE, 0), None)

    assert answer.result.rows == ROWS[: PAGE + 1]


def test_a_query_cut_here_keeps_its_whole_result_and_its_offset(endpoint):
    query = "SELECT ?s ?label WHERE { ?s ?p ?label } VALUES ?s { <https://example.org/zoo#E3> }"

    answer = _live(endpoint()).run(query, Window(2, 1), None)

    assert answer.result.rows == ROWS
    assert answer.page.offset == 1


def test_the_source_chosen_is_the_one_for_the_attached_endpoint(endpoint):
    taxonomy = Taxonomy()
    server = endpoint()
    attach_live_endpoint(taxonomy, EndpointSource(server.url))

    assert "127.0.0.1" in repr(source_of(taxonomy))


# ── a bound of its own, for a question that must not wait a minute ───────────


def test_a_live_query_bounded_by_the_caller_waits_no_longer_than_that_regression(
    endpoint, monkeypatch
):
    # Root cause: LiveSource ignored every caller timeout, so the 5 s check of an empty answer's terms
    # could wait the full minute, once per term.
    seen: list[float] = []

    def spy(_source, _text, timeout):
        seen.append(timeout)
        return ep.RemoteAnswer(COLUMNS, [])

    monkeypatch.setattr(ep, "query", spy)

    _live(endpoint()).bounded(SHORT_DEADLINE_S).run(LISTING, Window(PAGE, 0), None)

    assert seen == [SHORT_DEADLINE_S]


def test_a_bound_longer_than_the_sources_own_wait_does_not_lengthen_it(endpoint, monkeypatch):
    seen: list[float] = []
    monkeypatch.setattr(
        ep, "query", lambda _s, _t, timeout: seen.append(timeout) or ep.RemoteAnswer(COLUMNS, [])
    )

    _live(endpoint()).bounded(2 * A_MINUTE_S).run(LISTING, Window(PAGE, 0), None)

    assert seen == [live_watch.call_wait_s()]


def test_a_source_held_in_memory_needs_no_bound():
    source = LocalSource(Taxonomy())

    assert graph_source.bounded(source, SHORT_DEADLINE_S) is source

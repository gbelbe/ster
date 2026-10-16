"""The vocabulary of a live endpoint: a few aggregate queries, remembered for a while."""

from __future__ import annotations

import json

import pytest

from ster import live_vocabulary as lv
from ster.sparql_endpoint import EndpointError, EndpointSource
from tests._fake_endpoint import FakeEndpoint

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
PREDICATE_COUNTS = [(f"{NS}eats", "7"), (f"{NS}lives", "3")]
TYPE_COUNTS = [(f"{SKOS}Concept", "5")]
LANGUAGES = ["en", "fr"]
FIRST_MOMENT = 1000.0
COUNTING_QUERIES = 2  # predicates and types


def _bindings(columns: list[str], rows: list[list[str]]) -> tuple[int, str, bytes]:
    body = {
        "head": {"vars": columns},
        "results": {
            "bindings": [
                {c: {"type": "literal", "value": v} for c, v in zip(columns, row, strict=True)}
                for row in rows
            ]
        },
    }
    return 200, "application/sparql-results+json", json.dumps(body).encode()


def _reply(query: str) -> tuple[int, str, bytes]:
    if "LANG(" in query:
        return _bindings(["l"], [[tag] for tag in LANGUAGES])
    if "?t" in query:
        return _bindings(["t", "n"], [list(row) for row in TYPE_COUNTS])
    return _bindings(["p", "n"], [list(row) for row in PREDICATE_COUNTS])


@pytest.fixture
def endpoint():
    servers: list[FakeEndpoint] = []
    lv.forget_all()

    def start(reply=_reply) -> FakeEndpoint:
        servers.append(FakeEndpoint(reply))
        return servers[-1]

    yield start
    lv.forget_all()
    for server in servers:
        server.close()


def test_the_counts_of_predicates_and_types_are_the_endpoints(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint().url))

    assert dict(facts.predicates) == {f"{NS}eats": 7, f"{NS}lives": 3}
    assert dict(facts.types) == {f"{SKOS}Concept": 5}


def test_the_languages_are_sorted_tags(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint(lambda q: _reply(q)).url))

    assert facts.languages == sorted(LANGUAGES)


def test_every_request_is_an_aggregate_with_a_cap(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    counting = [r["query"] for r in server.requests if "COUNT" in r["query"]]
    assert len(counting) == COUNTING_QUERIES
    assert all("GROUP BY" in q and f"LIMIT {lv.TERM_CAP}" in q for q in counting)
    language = [r["query"] for r in server.requests if "LANG(" in r["query"]]
    assert len(language) == 1
    assert f"LIMIT {lv.LANGUAGE_CAP}" in language[0]


def test_a_second_ask_within_the_lifetime_does_not_reach_the_endpoint(endpoint, monkeypatch):
    server = endpoint()
    moment = [FIRST_MOMENT]
    monkeypatch.setattr(lv, "_now", lambda: moment[0])
    source = EndpointSource(server.url)

    first = lv.facts_of(source)
    sent = len(server.requests)
    moment[0] += lv.LIFETIME_S - 1
    second = lv.facts_of(source)

    assert second is first
    assert len(server.requests) == sent


def test_an_answer_older_than_its_lifetime_is_asked_for_again(endpoint, monkeypatch):
    server = endpoint()
    moment = [FIRST_MOMENT]
    monkeypatch.setattr(lv, "_now", lambda: moment[0])
    source = EndpointSource(server.url)

    lv.facts_of(source)
    sent = len(server.requests)
    moment[0] += lv.LIFETIME_S
    lv.facts_of(source)

    assert len(server.requests) == 2 * sent


def test_two_endpoints_do_not_share_their_memory(endpoint):
    one, other = endpoint(), endpoint()

    lv.facts_of(EndpointSource(one.url))
    lv.facts_of(EndpointSource(other.url))

    assert one.requests and other.requests


def test_a_failure_is_not_remembered(endpoint):
    server = endpoint((400, "text/plain", b"cannot count"))
    source = EndpointSource(server.url)

    with pytest.raises(EndpointError, match="cannot count"):
        lv.facts_of(source)
    sent = len(server.requests)
    with pytest.raises(EndpointError):
        lv.facts_of(source)

    assert len(server.requests) > sent


def test_languages_that_cannot_be_listed_leave_the_vocabulary_without_them(endpoint):
    def reply(query: str):
        return (400, "text/plain", b"too heavy") if "LANG(" in query else _reply(query)

    facts = lv.facts_of(EndpointSource(endpoint(reply).url))

    assert facts.languages == []
    assert facts.predicates


def test_the_timeout_is_the_live_one(endpoint, monkeypatch):
    seen: list[float] = []
    real = lv.endpoint.query

    def spy(source, text, timeout):
        seen.append(timeout)
        return real(source, text, timeout)

    monkeypatch.setattr(lv.endpoint, "query", spy)

    lv.facts_of(EndpointSource(endpoint().url))

    assert set(seen) == {lv.QUERY_TIMEOUT_S}


# ── what an agent is handed ───────────────────────────────────────────────────


def _live_taxonomy(url: str):
    from ster.live_source import attach_live_endpoint  # noqa: PLC0415
    from ster.model import Taxonomy  # noqa: PLC0415

    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(url))
    return taxonomy


def test_the_vocabulary_of_a_live_session_is_the_endpoints_counts(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    answer = mcp_context.vocabulary(_live_taxonomy(endpoint().url))

    assert answer["shape"] == "skos"
    assert [entry["count"] for entry in answer["predicates"]] == [7, 3]
    assert answer["languages"] == sorted(LANGUAGES)
    assert answer["namespaces"] == {"skos": SKOS}
    assert answer["types"][0]["prefixed"] == "skos:Concept"


def test_a_live_vocabulary_failure_is_an_answer_not_an_exception(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    answer = mcp_context.vocabulary(_live_taxonomy(endpoint((400, "text/plain", b"nope")).url))

    assert answer["error"] == "endpoint_error"
    assert "nope" in answer["message"]


def test_a_live_vocabulary_is_not_pinned_to_the_session_forever(endpoint, monkeypatch):
    from ster import mcp_context  # noqa: PLC0415

    server = endpoint()
    moment = [FIRST_MOMENT]
    monkeypatch.setattr(lv, "_now", lambda: moment[0])
    taxonomy = _live_taxonomy(server.url)

    mcp_context.vocabulary(taxonomy)
    sent = len(server.requests)
    moment[0] += lv.LIFETIME_S
    mcp_context.vocabulary(taxonomy)

    assert len(server.requests) == 2 * sent


def test_the_known_vocabulary_of_a_live_session_is_empty_until_it_was_counted(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    server = endpoint()
    taxonomy = _live_taxonomy(server.url)

    assert mcp_context.known_vocabulary(taxonomy) == {}
    assert server.requests == []

    mcp_context.vocabulary(taxonomy)

    assert mcp_context.known_vocabulary(taxonomy)["shape"] == "skos"


def test_the_known_vocabulary_of_a_local_session_is_its_vocabulary():
    from ster import mcp_context  # noqa: PLC0415
    from ster.model import Taxonomy  # noqa: PLC0415

    taxonomy = Taxonomy()

    assert mcp_context.known_vocabulary(taxonomy) == mcp_context.vocabulary(taxonomy)


def test_remembered_counts_are_forgotten_after_their_lifetime(endpoint, monkeypatch):
    moment = [FIRST_MOMENT]
    monkeypatch.setattr(lv, "_now", lambda: moment[0])
    source = EndpointSource(endpoint().url)
    assert lv.known(source) is None

    lv.facts_of(source)
    assert lv.known(source) is not None

    moment[0] += lv.LIFETIME_S
    assert lv.known(source) is None

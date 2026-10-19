"""The vocabulary of a live endpoint: bounded questions for names, never counts, remembered for a while."""

from __future__ import annotations

import json

import pytest

from ster import live_source
from ster import live_vocabulary as lv
from ster.sparql_endpoint import EndpointError, EndpointSource
from tests._fake_endpoint import FakeEndpoint

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
CONCEPT = f"{SKOS}Concept"
SCHEME = f"{SKOS}ConceptScheme"
EATS, LIVES, LABEL = f"{NS}eats", f"{NS}lives", f"{SKOS}prefLabel"
PREDICATES_OF = {CONCEPT: [LABEL, EATS], SCHEME: [LABEL, LIVES]}
FIRST_MOMENT = 1000.0
MANY_TYPES = 12
REQUESTS_FOR_TWO_TYPES = 3  # the types, then the predicates of each


def _bindings(column: str, values: list[str]) -> tuple[int, str, bytes]:
    body = {
        "head": {"vars": [column]},
        "results": {"bindings": [{column: {"type": "uri", "value": value}} for value in values]},
    }
    return 200, "application/sparql-results+json", json.dumps(body).encode()


def _reply(query: str) -> tuple[int, str, bytes]:
    for type_iri, predicates in PREDICATES_OF.items():
        if f"?s a <{type_iri}> ; ?p ?o" in query:
            return _bindings("p", predicates)
    if "?s a ?t" in query:
        return _bindings("t", [CONCEPT, SCHEME])
    return _bindings("p", [LABEL])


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


def test_the_types_are_the_names_the_endpoint_gave_in_its_order(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint().url))

    assert facts.types == [CONCEPT, SCHEME]


def test_the_predicates_are_those_of_the_instances_of_each_type_without_repeats(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint().url))

    assert facts.predicates == [LABEL, EATS, LIVES]


def test_no_request_counts_or_groups(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    sent = [r["query"] for r in server.requests]
    assert sent
    assert not any("COUNT" in q or "GROUP BY" in q for q in sent)


def test_every_request_is_a_distinct_with_a_cap(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    assert all(
        q.startswith("SELECT DISTINCT") and q.endswith(f"LIMIT {lv.TERM_CAP}")
        for q in (r["query"] for r in server.requests)
    )


def test_one_request_asks_for_the_types_and_one_per_type_for_its_predicates(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    sent = [r["query"] for r in server.requests]
    assert sum("?s a ?t" in q for q in sent) == 1
    assert sum(f"?s a <{CONCEPT}>" in q for q in sent) == 1
    assert sum(f"?s a <{SCHEME}>" in q for q in sent) == 1
    assert len(sent) == REQUESTS_FOR_TWO_TYPES


def test_only_the_first_types_are_asked_about(endpoint):
    types = [f"{NS}T{i}" for i in range(MANY_TYPES)]

    def reply(query: str):
        if "?s a ?t" in query:
            return _bindings("t", types)
        return _bindings("p", [LABEL])

    server = endpoint(reply)

    lv.facts_of(EndpointSource(server.url))

    assert len(server.requests) == 1 + lv.PROBED_TYPES


def test_a_type_that_cannot_be_written_as_an_iri_is_not_asked_about(endpoint):
    def reply(query: str):
        if "?s a ?t" in query:
            return _bindings("t", ["_:b0", "has space", f"{NS}Real"])
        return _bindings("p", [LABEL])

    server = endpoint(reply)

    lv.facts_of(EndpointSource(server.url))

    asked = [q for q in (r["query"] for r in server.requests) if "?s a <" in q]
    assert len(asked) == 1
    assert f"<{NS}Real>" in asked[0]


def test_with_no_type_the_predicates_are_asked_for_directly(endpoint):
    def reply(query: str):
        return _bindings("t", []) if "?s a ?t" in query else _bindings("p", [EATS])

    server = endpoint(reply)

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.types == []
    assert facts.predicates == [EATS]
    assert server.requests[-1]["query"].startswith("SELECT DISTINCT ?p WHERE { ?s ?p ?o }")


def test_a_type_whose_predicates_cannot_be_asked_is_skipped_and_the_others_still_tell(endpoint):
    def reply(query: str):
        if f"?s a <{CONCEPT}>" in query:
            return 400, "text/plain", b"cannot unfold"
        return _reply(query)

    facts = lv.facts_of(EndpointSource(endpoint(reply).url))

    assert facts.predicates == [LABEL, LIVES]
    assert facts.types == [CONCEPT, SCHEME]


def test_the_types_that_cannot_be_listed_fail_the_whole_vocabulary(endpoint):
    server = endpoint((400, "text/plain", b"cannot list"))

    with pytest.raises(EndpointError, match="cannot list"):
        lv.facts_of(EndpointSource(server.url))


def test_a_failure_is_not_remembered(endpoint):
    server = endpoint((400, "text/plain", b"cannot list"))
    source = EndpointSource(server.url)

    with pytest.raises(EndpointError):
        lv.facts_of(source)
    sent = len(server.requests)
    with pytest.raises(EndpointError):
        lv.facts_of(source)

    assert len(server.requests) > sent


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

    assert one.requests
    assert other.requests


def test_every_question_waits_as_long_as_a_live_query_does(endpoint, monkeypatch):
    seen: list[float] = []
    real = lv.endpoint.query

    def spy(source, text, timeout):
        seen.append(timeout)
        return real(source, text, timeout)

    monkeypatch.setattr(lv.endpoint, "query", spy)

    lv.facts_of(EndpointSource(endpoint().url))

    assert set(seen) == {live_source.LIVE_TIMEOUT_S}


# ── what an agent is handed ───────────────────────────────────────────────────


def _live_taxonomy(url: str):
    from ster.live_source import attach_live_endpoint  # noqa: PLC0415
    from ster.model import Taxonomy  # noqa: PLC0415

    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(url))
    return taxonomy


def test_the_vocabulary_of_a_live_session_is_the_endpoints_names(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    answer = mcp_context.vocabulary(_live_taxonomy(endpoint().url))

    assert answer["shape"] == "skos"
    assert [entry["prefixed"] for entry in answer["predicates"]] == [
        "skos:prefLabel",
        "<https://example.org/zoo#eats>",
        "<https://example.org/zoo#lives>",
    ]
    assert all("count" not in entry for entry in answer["predicates"] + answer["types"])
    assert answer["languages"] == []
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


def test_the_known_vocabulary_of_a_live_session_is_empty_until_it_was_asked_for(endpoint):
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


def test_remembered_names_are_forgotten_after_their_lifetime(endpoint, monkeypatch):
    moment = [FIRST_MOMENT]
    monkeypatch.setattr(lv, "_now", lambda: moment[0])
    source = EndpointSource(endpoint().url)
    assert lv.known(source) is None

    lv.facts_of(source)
    assert lv.known(source) is not None

    moment[0] += lv.LIFETIME_S
    assert lv.known(source) is None

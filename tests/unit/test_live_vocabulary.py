"""The vocabulary of a live endpoint: bounded questions for names, never counts, remembered for a while."""

from __future__ import annotations

import json
import threading
import time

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

    def start(reply=_reply, *, threaded: bool = False) -> FakeEndpoint:
        servers.append(FakeEndpoint(reply, threaded=threaded))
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


# ── which types are asked about, and how: the domain's own first, together ────

RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
OWL_NS = "http://www.w3.org/2002/07/owl#"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"
OWN_A, OWN_B = f"{NS}Animal", f"{NS}Keeper"
META_TYPES = [f"{RDF_NS}Property", f"{OWL_NS}Class", f"{RDFS_NS}Datatype", f"{XSD_NS}string"]
SLOW = 0.15


def _typed(types, *, slow=0.0, failing=(), tracker=None):
    """The replies of an endpoint naming *types*; each predicate question can be slow, fail, and be counted while in flight."""
    lock = threading.Lock()

    def reply(query: str):
        if "?s a ?t" in query:
            return _bindings("t", types)
        if tracker is not None:
            with lock:
                tracker["inflight"] += 1
                tracker["peak"] = max(tracker["peak"], tracker["inflight"])
        try:
            time.sleep(slow)
            if any(f"<{each}>" in query for each in failing):
                return 500, "text/plain", b"cannot unfold"
            owner = next((each for each in types if f"?s a <{each}>" in query), "")
            return _bindings("p", [f"{owner}/p"])
        finally:
            if tracker is not None:
                with lock:
                    tracker["inflight"] -= 1

    return reply


def _asked_types(server) -> list[str]:
    return [
        r["query"].split("?s a <")[1].split(">")[0]
        for r in server.requests
        if "?s a <" in r["query"]
    ]


def test_domain_types_are_probed_before_w3c_types(endpoint):
    server = endpoint(_typed([META_TYPES[0], OWN_A, META_TYPES[1], OWN_B]), threaded=True)

    lv.facts_of(EndpointSource(server.url))

    assert sorted(_asked_types(server)) == sorted([OWN_A, OWN_B])


@pytest.mark.parametrize("meta", [RDF_NS, RDFS_NS, OWL_NS, XSD_NS])
def test_each_meta_vocabulary_namespace_is_skipped(endpoint, meta):
    server = endpoint(_typed([f"{meta}Thing", OWN_A]), threaded=True)

    lv.facts_of(EndpointSource(server.url))

    assert _asked_types(server) == [OWN_A]


def test_skos_types_are_the_readers_own_and_are_still_probed(endpoint):
    server = endpoint(_typed([f"{RDF_NS}Property", CONCEPT]), threaded=True)

    lv.facts_of(EndpointSource(server.url))

    assert _asked_types(server) == [CONCEPT]


def test_an_endpoint_naming_only_meta_types_is_still_described(endpoint):
    server = endpoint(_typed(META_TYPES), threaded=True)

    facts = lv.facts_of(EndpointSource(server.url))

    assert sorted(_asked_types(server)) == sorted(META_TYPES)
    assert facts.predicates


def test_at_most_the_usual_number_of_domain_types_is_asked_about(endpoint):
    own = [f"{NS}T{i}" for i in range(MANY_TYPES)]
    server = endpoint(_typed([*META_TYPES, *own]), threaded=True)

    lv.facts_of(EndpointSource(server.url))

    assert len(_asked_types(server)) == lv.PROBED_TYPES
    assert set(_asked_types(server)) <= set(own)


def test_the_predicate_questions_are_in_flight_together(endpoint):
    tracker = {"inflight": 0, "peak": 0}
    own = [f"{NS}T{i}" for i in range(lv.PROBED_TYPES)]
    server = endpoint(_typed(own, slow=SLOW, tracker=tracker), threaded=True)

    lv.facts_of(EndpointSource(server.url))

    assert 1 < tracker["peak"] <= lv.PROBE_WORKERS


def test_the_questions_take_less_time_together_than_one_after_the_other(endpoint):
    own = [f"{NS}T{i}" for i in range(lv.PROBED_TYPES)]
    server = endpoint(_typed(own, slow=SLOW), threaded=True)

    started = time.monotonic()
    lv.facts_of(EndpointSource(server.url))

    assert time.monotonic() - started < SLOW * lv.PROBED_TYPES


def test_the_predicates_follow_the_order_the_types_were_named(endpoint):
    own = [f"{NS}T{i}" for i in range(lv.PROBED_TYPES)]

    # the first type answers last: a parallel run must not reorder by arrival
    def reply(query: str):
        if "?s a ?t" in query:
            return _bindings("t", own)
        if f"?s a <{own[0]}>" in query:
            time.sleep(SLOW)
        owner = next(each for each in own if f"?s a <{each}>" in query)
        return _bindings("p", [f"{owner}/p"])

    server = endpoint(reply, threaded=True)

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.predicates == [f"{each}/p" for each in own]


def test_a_failing_type_is_skipped_and_the_others_still_tell(endpoint):
    own = [f"{NS}T{i}" for i in range(3)]
    server = endpoint(_typed(own, failing=[own[1]]), threaded=True)

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.predicates == [f"{own[0]}/p", f"{own[2]}/p"]


def test_blank_node_and_non_iri_types_are_never_probed(endpoint):
    server = endpoint(_typed(["_:b0", "not an iri", OWN_A]), threaded=True)

    lv.facts_of(EndpointSource(server.url))

    assert _asked_types(server) == [OWN_A]


def test_the_vocabulary_of_a_warmed_live_session_is_known_without_asking(endpoint):
    from ster import mcp_context, warmup  # noqa: PLC0415
    from ster import sparql_endpoint as ep  # noqa: PLC0415
    from tests.unit.test_live_session import SCHEMA_TTL  # noqa: PLC0415

    typed = _typed([OWN_A, OWN_B])

    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 200, "text/turtle", SCHEMA_TTL
        return typed(query)

    server = endpoint(reply, threaded=True)
    taxonomy = ep.load(ep.EndpointSource(server.url, live=True)).taxonomy
    warmup._warm(taxonomy, threading.Event())
    sent = len(server.requests)

    mcp_context.vocabulary(taxonomy)

    assert len(server.requests) == sent

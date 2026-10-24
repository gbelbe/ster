"""The vocabulary of a live endpoint: bounded questions for names, never counts, remembered for a while."""

from __future__ import annotations

import json
import threading
import time

import pytest

from ster import live_source
from ster import live_vocabulary as lv
from ster.sparql_endpoint import EndpointError, EndpointSource
from tests.support.fake_endpoint import FakeEndpoint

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


DOMAIN = "http://www.w3.org/2000/01/rdf-schema#domain"
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
OWL_NS = "http://www.w3.org/2002/07/owl#"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"
ANIMAL, KEEPER = f"{NS}Animal", f"{NS}Keeper"
META_TYPES = [f"{RDF_NS}Property", f"{OWL_NS}Class", f"{RDFS_NS}Datatype", f"{XSD_NS}string"]
KEPT_BY = f"{NS}keptBy"
LINKS = [(KEPT_BY, ANIMAL, KEEPER), (EATS, ANIMAL, f"{NS}Food")]
SLOW = 0.15
OWN_TYPE_COUNT = 12


def _table(columns: list[str], rows: list[list[str]]) -> tuple[int, str, bytes]:
    body = {
        "head": {"vars": columns},
        "results": {
            "bindings": [
                {c: {"type": "uri", "value": v} for c, v in zip(columns, row, strict=True)}
                for row in rows
            ]
        },
    }
    return 200, "application/sparql-results+json", json.dumps(body).encode()


def _bindings(column: str, values: list[str]) -> tuple[int, str, bytes]:
    return _table([column], [[value] for value in values])


ONTOLOGY = "https://example.org/zoo"
KINDS_OF_CLASS = 2  # owl:Class and rdfs:Class
HEADER_AND_SCHEMES = 2
SUBJECT_WRITTEN_TWICE = 2  # ?s in the select and in the pattern, nothing else
RDFS_LABEL = "http://www.w3.org/2000/01/rdf-schema#label"


def _zoo(types=(CONCEPT, SCHEME), links=LINKS, classes=(), **options):
    """An endpoint with *types*, whose object properties are *links*, classes *classes* and schemes *schemes*; a
    question naming one of *failing* answers 500."""
    lock = threading.Lock()
    schemes = options.get("schemes", ())
    labelled_by = options.get("labelled_by", (RDFS_LABEL,))
    slow, failing, tracker = (
        options.get("slow", 0.0),
        options.get("failing", ()),
        options.get("tracker"),
    )

    def reply(query: str):
        if tracker is not None:
            with lock:
                tracker["inflight"] += 1
                tracker["peak"] = max(tracker["peak"], tracker["inflight"])
        try:
            time.sleep(slow)
            if any(f in query for f in failing):
                return 500, "text/plain", b"cannot unfold"
            if "?s a ?t" in query:
                return _bindings("t", list(types))
            if "?s ?o" not in query and "LIMIT 1" in query and "?s <" in query:
                predicate = query.split("?s <")[1].split(">")[0]
                return _bindings("s", [f"{NS}x"] if predicate in labelled_by else [])
            if query.startswith(
                "SELECT ?p ?o WHERE"
            ):  # the triples of one entity: this endpoint holds none
                return _table(["p", "o"], [])
            if f"?o a <{OWL_NS}Ontology>" in query:
                return _bindings("o", [ONTOLOGY])
            if f"?scheme a <{SKOS}ConceptScheme>" in query:
                return _bindings("scheme", list(schemes))
            if f"?c a <{OWL_NS}Class>" in query:
                return _bindings("c", list(classes))
            if f"?c a <{RDFS_NS}Class>" in query:
                return _bindings("c", [])
            if "rdfs:domain" in query or DOMAIN in query:
                return _table(["p", "d", "r"], [list(link) for link in links])
            owner = next((each for each in types if f"?s a <{each}>" in query), "")
            return _bindings("s", [f"{owner}/instance"])
        finally:
            if tracker is not None:
                with lock:
                    tracker["inflight"] -= 1

    return reply


def _sent(server) -> list[str]:
    return [r["query"] for r in server.requests]


def _asked_for_an_example(server) -> list[str]:
    return [q.split("?s a <")[1].split(">")[0] for q in _sent(server) if "?s a <" in q]


@pytest.fixture
def endpoint():
    servers: list[FakeEndpoint] = []
    lv.forget_all()

    def start(reply=None, *, threaded: bool = True) -> FakeEndpoint:
        servers.append(FakeEndpoint(reply or _zoo(), threaded=threaded))
        return servers[-1]

    yield start
    lv.forget_all()
    for server in servers:
        server.close()


# ── the three things an agent writing a query needs ───────────────────────────


def test_the_types_are_the_names_the_endpoint_gave_in_its_order(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint().url))

    assert facts.types == [CONCEPT, SCHEME]


def test_the_types_of_the_domain_come_before_the_meta_vocabularies(endpoint):
    server = endpoint(_zoo(types=[META_TYPES[0], ANIMAL, META_TYPES[1], KEEPER]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.types == [ANIMAL, KEEPER, META_TYPES[0], META_TYPES[1]]


def test_each_type_that_holds_data_has_an_example_subject(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint(_zoo(types=[ANIMAL, KEEPER])).url))

    assert facts.examples == {ANIMAL: f"{ANIMAL}/instance", KEEPER: f"{KEEPER}/instance"}


def test_a_meta_type_has_no_example_when_the_domain_has_types(endpoint):
    server = endpoint(_zoo(types=[META_TYPES[0], ANIMAL]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert list(facts.examples) == [ANIMAL]
    assert _asked_for_an_example(server) == [ANIMAL]


def test_an_endpoint_naming_only_meta_types_is_still_described(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint(_zoo(types=META_TYPES)).url))

    assert sorted(facts.examples) == sorted(META_TYPES)


def test_at_most_the_usual_number_of_types_get_an_example(endpoint):
    own = [f"{NS}T{i}" for i in range(OWN_TYPE_COUNT)]
    server = endpoint(_zoo(types=[*META_TYPES, *own]))

    lv.facts_of(EndpointSource(server.url))

    assert len(_asked_for_an_example(server)) == lv.PROBED_TYPES
    assert set(_asked_for_an_example(server)) <= set(own)


def test_a_type_that_cannot_be_written_as_an_iri_is_not_asked_about(endpoint):
    server = endpoint(_zoo(types=["_:b0", "has space", ANIMAL]))

    lv.facts_of(EndpointSource(server.url))

    assert _asked_for_an_example(server) == [ANIMAL]


def test_the_links_are_the_object_properties_with_their_domain_and_range(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint().url))

    assert [(link.predicate, link.domain, link.range) for link in facts.links] == LINKS


def test_the_predicates_are_those_the_links_declare_without_repeats(endpoint):
    links = [*LINKS, (KEPT_BY, KEEPER, ANIMAL)]

    facts = lv.facts_of(EndpointSource(endpoint(_zoo(links=links)).url))

    assert facts.predicates == [KEPT_BY, EATS]


def test_a_domain_or_a_range_that_is_not_an_iri_leaves_the_link_out(endpoint):
    links = [(KEPT_BY, "_:union", KEEPER), (EATS, ANIMAL, f"{NS}Food")]

    facts = lv.facts_of(EndpointSource(endpoint(_zoo(links=links)).url))

    assert [link.predicate for link in facts.links] == [EATS]


def test_no_question_goes_to_the_instances_for_their_predicates(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    assert not any("?s ?p ?o" in q or "?p ?o" in q for q in _sent(server))


def test_no_request_counts_or_groups(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    assert _sent(server)
    assert not any("COUNT" in q or "GROUP BY" in q for q in _sent(server))


def test_every_request_has_a_cap(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    assert all("LIMIT" in q for q in _sent(server))


def test_the_object_properties_are_asked_with_one_question_of_their_own(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    assert sum("rdfs:domain" in q or DOMAIN in q for q in _sent(server)) == 1


def test_the_classes_are_the_owl_and_rdfs_classes_the_endpoint_declares(endpoint):
    server = endpoint(_zoo(classes=[ANIMAL, KEEPER]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.classes == [ANIMAL, KEEPER]


def test_the_classes_are_asked_for_with_one_pattern_each_and_a_cap(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    asked = [q for q in _sent(server) if "?c a <" in q]
    assert len(asked) == KINDS_OF_CLASS
    assert all(q.endswith(f"LIMIT {lv.CLASS_CAP}") for q in asked)


def test_classes_that_cannot_be_read_are_unknown_not_none_regression(endpoint):
    # Root cause: the same silence as the predicates; a count of classes built on it would say zero.
    server = endpoint(_zoo(failing=[f"?c a <{OWL_NS}Class>"]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.classes is None
    assert "the classes" in [part for part, _reason in facts.not_read]
    assert facts.predicates == [KEPT_BY, EATS]


def test_the_ontology_header_is_the_first_declared_ontology(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint().url))

    assert facts.ontology == ONTOLOGY


def test_the_concept_schemes_are_the_ones_the_endpoint_declares(endpoint):
    schemes = [f"{NS}Zoos", f"{NS}Diets"]

    facts = lv.facts_of(EndpointSource(endpoint(_zoo(schemes=schemes)).url))

    assert facts.schemes == schemes


def test_the_header_and_the_schemes_are_asked_with_a_pattern_and_a_cap_each(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    asked = [q for q in _sent(server) if "?o a <" in q or "?scheme a <" in q]
    assert len(asked) == HEADER_AND_SCHEMES
    assert all("LIMIT" in q for q in asked)


@pytest.mark.parametrize(
    ("pattern", "part"),
    [("?o a <", "the ontology header"), ("?scheme a <", "the concept schemes")],
)
def test_a_header_or_schemes_that_cannot_be_read_are_unknown_not_none_regression(
    endpoint, pattern, part
):
    # Root cause: the same silence as the predicates; an overview built on it would say "no scheme".
    facts = lv.facts_of(EndpointSource(endpoint(_zoo(failing=[pattern])).url))

    assert part in [name for name, _reason in facts.not_read]
    assert (facts.ontology if part.endswith("header") else facts.schemes) is None


def test_the_parts_that_were_read_are_listed_with_the_ones_that_were_not(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint(_zoo(failing=["?scheme a <"])).url))

    assert "the types" in facts.read
    assert "the concept schemes" not in facts.read


def test_the_label_predicates_are_the_standard_ones_that_have_a_subject(endpoint):
    labelled = ("http://www.w3.org/2004/02/skos/core#prefLabel", RDFS_LABEL)

    facts = lv.facts_of(EndpointSource(endpoint(_zoo(labelled_by=labelled)).url))

    assert facts.label_predicates == list(labelled)


def test_a_standard_label_predicate_nobody_uses_is_absent_not_unread(endpoint):
    facts = lv.facts_of(EndpointSource(endpoint(_zoo(labelled_by=())).url))

    assert facts.label_predicates == []
    assert "the label predicates" in facts.read


def test_each_label_predicate_is_asked_on_its_own_with_one_pattern_and_a_limit_of_one(endpoint):
    server = endpoint()

    lv.facts_of(EndpointSource(server.url))

    asked = [q for q in _sent(server) if "?s <" in q and "LIMIT 1" in q]
    assert len(asked) == len(lv.label_terms())
    assert all(q.count("?") == SUBJECT_WRITTEN_TWICE for q in asked)  # one pattern, no join


def test_a_label_predicate_whose_question_failed_is_unread_not_absent_regression(endpoint):
    # Root cause: a question that failed is not an answer of "nobody uses it"; both were an empty list.
    server = endpoint(_zoo(failing=[f"?s <{RDFS_LABEL}>"]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert "the label predicates" in [part for part, _reason in facts.not_read]
    assert RDFS_LABEL not in facts.label_predicates


def test_a_property_with_a_literal_range_is_an_attribute_not_a_link(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    links = [(KEPT_BY, ANIMAL, KEEPER), (f"{NS}age", ANIMAL, f"{XSD_NS}integer")]
    server = endpoint(_zoo(types=[ANIMAL, KEEPER], links=links))

    answer = mcp_context.vocabulary(_live_taxonomy(server.url))

    assert [entry["predicate"] for entry in answer["links"]] == ["ster_zoo:keptBy"]
    assert [(e["predicate"], e["to"]) for e in answer["attributes"]] == [
        ("ster_zoo:age", "xsd:integer")
    ]


def test_the_properties_of_the_types_that_hold_data_come_first(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    unheld = f"{NS}Unheld"
    links = [(f"{NS}own", unheld, KEEPER), (KEPT_BY, ANIMAL, KEEPER)]
    server = endpoint(_zoo(types=[ANIMAL, KEEPER], links=links))

    answer = mcp_context.vocabulary(_live_taxonomy(server.url))

    assert [entry["predicate"] for entry in answer["links"]] == ["ster_zoo:keptBy", "ster_zoo:own"]


def test_the_label_predicates_reach_the_agent_written_short(endpoint):
    from ster import mcp_context  # noqa: PLC0415

    answer = mcp_context.vocabulary(_live_taxonomy(endpoint().url))

    assert answer["label_predicates"] == ["rdfs:label"]


# ── what could not be read is told, never an empty list ──────────────────────


def test_links_that_cannot_be_read_leave_the_predicates_unknown_not_empty_regression(endpoint):
    # Root cause: a question that failed was swallowed as an empty list, and an agent read "no predicate".
    server = endpoint(_zoo(failing=["rdfs:domain", DOMAIN]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert facts.predicates is None
    assert facts.links == []
    assert [part for part, _reason in facts.not_read] == ["the object properties"]
    assert "cannot unfold" in facts.not_read[0][1]


def test_an_example_that_cannot_be_had_does_not_spoil_the_others(endpoint):
    server = endpoint(_zoo(types=[ANIMAL, KEEPER], failing=[f"?s a <{ANIMAL}>"]))

    facts = lv.facts_of(EndpointSource(server.url))

    assert list(facts.examples) == [KEEPER]
    assert facts.predicates == [KEPT_BY, EATS]
    assert facts.not_read == []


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


def test_the_questions_after_the_types_are_in_flight_together(endpoint):
    tracker = {"inflight": 0, "peak": 0}
    own = [f"{NS}T{i}" for i in range(lv.PROBED_TYPES)]
    server = endpoint(_zoo(types=own, slow=SLOW, tracker=tracker))

    lv.facts_of(EndpointSource(server.url))

    assert 1 < tracker["peak"] <= lv.PROBE_WORKERS


def test_the_examples_follow_the_order_the_types_were_named(endpoint):
    own = [f"{NS}T{i}" for i in range(lv.PROBED_TYPES)]

    # the first type answers last: a parallel run must not reorder by arrival
    def reply(query: str):
        if f"?s a <{own[0]}>" in query:
            time.sleep(SLOW)
        return _zoo(types=own)(query)

    facts = lv.facts_of(EndpointSource(endpoint(reply).url))

    assert list(facts.examples) == own


# ── a first call that takes long: shared, bounded, and it goes on after the wait ──

SHORT_BUDGET = 0.2
SLOW_FIRST = 0.6


def test_two_first_calls_at_once_ask_the_endpoint_only_once(endpoint):
    server = endpoint(_zoo(slow=0.05))
    source = EndpointSource(server.url)
    answers: list[lv.LiveFacts] = []

    callers = [
        threading.Thread(target=lambda: answers.append(lv.facts_of(source))) for _ in range(2)
    ]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join()
    single = len(server.requests)
    lv.forget_all()
    alone = endpoint(_zoo(slow=0.05))
    lv.facts_of(EndpointSource(alone.url))

    assert answers[0] is answers[1]
    assert single == len(alone.requests)


def test_a_first_call_longer_than_its_budget_is_told_still_reading(endpoint, monkeypatch):
    monkeypatch.setattr(lv, "FIRST_CALL_BUDGET_S", SHORT_BUDGET)
    source = EndpointSource(endpoint(_zoo(slow=SLOW_FIRST)).url)

    with pytest.raises(lv.StillReading) as raised:
        lv.facts_of(source)

    assert "still" in str(raised.value)
    assert isinstance(raised.value, EndpointError)


def test_the_reading_goes_on_after_the_budget_and_the_next_call_has_its_result(
    endpoint, monkeypatch
):
    monkeypatch.setattr(lv, "FIRST_CALL_BUDGET_S", SHORT_BUDGET)
    server = endpoint(_zoo(slow=0.1))
    source = EndpointSource(server.url)
    with pytest.raises(lv.StillReading):
        lv.facts_of(source)

    facts = lv.facts_of(source, budget=30)
    sent = len(server.requests)
    again = lv.facts_of(source)

    assert facts.types
    assert again is facts
    assert len(server.requests) == sent


def test_a_budget_given_to_the_call_wins_over_the_default(endpoint, monkeypatch):
    monkeypatch.setattr(lv, "FIRST_CALL_BUDGET_S", SHORT_BUDGET)
    source = EndpointSource(endpoint(_zoo(slow=0.1)).url)

    assert lv.facts_of(source, budget=30).types


def test_the_answer_to_a_tool_while_still_reading_is_loading_not_a_failure(endpoint, monkeypatch):
    from ster import mcp_context  # noqa: PLC0415

    monkeypatch.setattr(lv, "FIRST_CALL_BUDGET_S", SHORT_BUDGET)
    answer = mcp_context.vocabulary(_live_taxonomy(endpoint(_zoo(slow=SLOW_FIRST)).url))

    assert answer["error"] == "loading"
    assert "still" in answer["message"]


def test_an_answer_that_is_a_loading_or_a_failure_is_never_told_complete_regression(
    endpoint, monkeypatch
):
    # Root cause (seen against a real endpoint): a 'loading' answer carried complete: true and not_read: [], because
    # nothing was unread in an answer that had read nothing.
    from ster import knowledge  # noqa: PLC0415

    monkeypatch.setattr(lv, "FIRST_CALL_BUDGET_S", SHORT_BUDGET)
    taxonomy = _live_taxonomy(endpoint(_zoo(slow=SLOW_FIRST)).url)

    answer = knowledge.knowledge_of(taxonomy).vocabulary()

    assert answer["error"] == "loading"
    assert answer["complete"] is False


# ── remembered for a while ────────────────────────────────────────────────────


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

    assert set(seen) == {live_source.LIVE_TIMEOUT_S, lv.LABEL_PROBE_S}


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
    assert answer["links"][0] == {
        "predicate": "ster_zoo:keptBy",
        "from": "ster_zoo:Animal",
        "to": "ster_zoo:Keeper",
    }
    assert answer["examples"]["skos:Concept"] == f"{CONCEPT}/instance"
    assert [entry["prefixed"] for entry in answer["predicates"]] == [
        "ster_zoo:keptBy",
        "ster_zoo:eats",
    ]
    assert all("count" not in entry for entry in answer["predicates"] + answer["types"])
    assert answer["languages"] == []
    assert answer["namespaces"] == {"skos": SKOS, "ster_zoo": NS}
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


def test_the_unread_object_properties_of_a_live_session_are_told_not_listed_as_none_regression(
    endpoint,
):
    from ster import mcp_context  # noqa: PLC0415

    server = endpoint(_zoo(failing=["rdfs:domain", DOMAIN]))

    answer = mcp_context.vocabulary(_live_taxonomy(server.url))

    assert answer["predicates"] is None
    assert answer["not_read"][0]["part"] == "the object properties"
    assert "cannot unfold" in answer["not_read"][0]["reason"]


def test_the_vocabulary_of_a_warmed_live_session_is_known_without_asking(endpoint):
    from ster import mcp_context, warmup  # noqa: PLC0415
    from ster import sparql_endpoint as ep  # noqa: PLC0415
    from tests.unit.test_live_session import SCHEMA_TTL  # noqa: PLC0415

    typed = _zoo(types=[ANIMAL, KEEPER])

    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 200, "text/turtle", SCHEMA_TTL
        return typed(query)

    server = endpoint(reply)
    taxonomy = ep.load(ep.EndpointSource(server.url, live=True)).taxonomy
    warmup._warm(taxonomy, threading.Event())
    sent = len(server.requests)

    mcp_context.vocabulary(taxonomy)

    assert len(server.requests) == sent

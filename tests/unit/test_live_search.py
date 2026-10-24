"""Finding a name at an endpoint: the declared names first, then the instances, each bounded, and told apart.

A search that found nothing in a part is not a search that found nothing: the answer names what it searched and
what it could not.
"""

from __future__ import annotations

import re

import pytest

from ster import live_search
from ster import sparql_endpoint as ep
from tests.support.fake_endpoint import layered
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, NS, RDFS_LABEL, _table, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

LION, KEEPER_ANN = f"{NS}data/lion", f"{NS}data/ann"
INSTANCES = [(LION, ANIMAL, "Leo the Lion"), (KEEPER_ANN, KEEPER, "Ann the Lionheart")]
FEW = 1


def _world(
    instances=INSTANCES, *, instance_failure: bool = False, type_failure: bool = False, **zoo
):
    """An endpoint declaring Animal and Keeper, holding *instances* as (uri, type, label)."""

    def types_of(query: str):
        if type_failure:
            return 500, "text/plain", b"cannot unfold types"
        asked = re.findall(r"<([^>]+)>", query.split("VALUES ?s", 1)[1])
        return _table(["s", "t"], [[uri, kind] for uri, kind, _ in instances if uri in asked])

    def by_label(query: str):
        if "VALUES ?s" in query:
            return types_of(query)
        if "CONTAINS(LCASE(STR(?l))" not in query:
            return None
        if instance_failure:
            return 500, "text/plain", b"cannot unfold"
        needle = re.search(r'"((?:[^"\\]|\\.)*)"\)\)', query).group(1)
        wanted = re.search(r"\?s a <([^>]+)>", query)
        rows = [
            [uri, label]
            for uri, kind, label in instances
            if needle in label.lower() and (wanted is None or wanted.group(1) == kind)
        ]
        return _table(["s", "l"], rows)

    return layered(by_label, _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER], **zoo))


@pytest.fixture
def world(live_knowledge):
    return lambda reply=None: live_knowledge(reply or _world())


def _type_queries(server) -> list[str]:
    return [r["query"] for r in server.requests if "VALUES ?s" in r["query"]]


def _instance_queries(server) -> list[str]:
    return [r["query"] for r in server.requests if "CONTAINS(LCASE" in r["query"]]


def test_a_declared_name_is_found_in_the_schema_without_asking_the_instances(world):
    server, live = world()

    found = live.search("anim", 10, "en", None)

    assert [(hit["uri"], hit["kind"], hit["source"]) for hit in found.hits] == [
        (ANIMAL, "class", "schema")
    ]
    assert _instance_queries(server) == []


def test_the_answer_says_what_was_searched(world):
    _server, live = world()

    found = live.search("anim", 10, "en", None)

    assert found.searched == [live_search.SEARCHED_DECLARED]
    assert found.complete is False  # the instances were not searched


def test_a_name_the_schema_does_not_know_is_looked_for_among_the_labels(world):
    server, live = world()

    found = live.search("lion", 10, "en", None)

    assert [hit["uri"] for hit in found.hits] == [LION, KEEPER_ANN]
    assert {hit["source"] for hit in found.hits} == {"endpoint"}
    assert found.hits[0]["label"] == "Leo the Lion"
    assert len(_instance_queries(server)) == 1


def test_the_label_search_is_one_pattern_with_a_filter_a_limit_and_no_count(world):
    server, live = world()

    live.search("lion", 7, "en", None)

    [query] = _instance_queries(server)
    assert f"?s <{RDFS_LABEL}> ?l" in query
    assert query.endswith("LIMIT 7")
    assert "COUNT" not in query
    assert "?s a <" not in query


def test_within_a_type_only_its_instances_are_looked_for(world):
    server, live = world()

    found = live.search("lion", 10, "en", ANIMAL)

    assert [hit["uri"] for hit in found.hits] == [LION]
    assert f"?s a <{ANIMAL}>" in _instance_queries(server)[0]
    assert found.searched == [live_search.SEARCHED_DECLARED, f"the instances of {ANIMAL}"]


def test_within_a_type_given_by_its_local_name_is_understood(world):
    _server, live = world()

    found = live.search("lion", 10, "en", "Animal")

    assert [hit["uri"] for hit in found.hits] == [LION]


def test_a_search_among_the_instances_that_failed_is_not_an_empty_answer_regression(world):
    # Root cause: a failed question was an empty list, and an agent read "nothing is called that".
    _server, live = world(_world(instance_failure=True))

    found = live.search("lion", 10, "en", None)

    assert found.hits == []
    assert found.complete is False
    assert found.not_read[0]["part"] == live_search.INSTANCES_PART
    assert "cannot unfold" in found.not_read[0]["reason"]


def test_a_search_that_found_in_the_schema_does_not_ask_for_more(world):
    server, live = world()

    live.search("keeper", 10, "en", None)

    assert _instance_queries(server) == []


def test_the_instance_question_waits_no_longer_than_the_search_bound(world, monkeypatch):
    seen: list[float] = []
    real = ep.query

    def spy(source, text, timeout):
        if "CONTAINS(LCASE" in text:
            seen.append(timeout)
        return real(source, text, timeout)

    monkeypatch.setattr(ep, "query", spy)
    _server, live = world()

    live.search("lion", 10, "en", None)

    assert seen == [live_search.SEARCH_TIMEOUT_S]


def test_a_quote_in_the_name_cannot_break_the_question(world):
    server, live = world()

    live.search('li"on\\', 10, "en", None)

    [query] = _instance_queries(server)
    assert 'li\\"on\\\\' in query


def test_an_empty_name_asks_nothing(world):
    server, live = world()
    sent = len(server.requests)

    found = live.search("   ", 10, "en", None)

    assert found.hits == []
    assert len(server.requests) == sent


def test_with_no_label_predicate_the_instances_are_not_searched_and_it_is_said(world):
    server, live = world(_world(labelled_by=()))

    found = live.search("lion", 10, "en", None)

    assert found.hits == []
    assert _instance_queries(server) == []
    assert live_search.NO_LABEL_PREDICATE in [p["reason"] for p in found.not_read]


def test_no_more_hits_than_the_limit_come_back(world):
    _server, live = world()

    found = live.search("lion", FEW, "en", None)

    assert len(found.hits) == FEW


def test_a_misspelt_name_that_matches_nothing_offers_the_closest_declared_name_regression(world):
    # Root cause: "componnt" found nothing and said nothing more, where a query naming it is given a did_you_mean.
    _server, live = world()

    found = live.search("animl", 10, "en", None)

    assert found.hits == []
    assert found.did_you_mean == ["Animal"]
    assert found.as_dict()["did_you_mean"] == ["Animal"]


def test_a_search_with_hits_or_with_nothing_close_offers_no_suggestion(world):
    _server, live = world()

    assert live.search("anim", 10, "en", None).did_you_mean == []
    assert live.search("zzzzzz", 10, "en", None).did_you_mean == []
    assert "did_you_mean" not in live.search("zzzzzz", 10, "en", None).as_dict()


def test_a_label_search_that_ran_in_full_and_found_nothing_is_complete_regression(world):
    # Root cause: complete was always False while not_read stayed empty, so an agent saw "incomplete" with no reason.
    _server, live = world()

    found = live.search("zzzzzz", 10, "en", None)

    assert found.not_read == []
    assert found.complete is True


def test_a_label_search_cut_by_the_limit_is_not_complete(world):
    _server, live = world()

    assert live.search("lion", FEW, "en", None).complete is False


def test_an_instance_found_by_label_is_told_with_its_type(world):
    _server, live = world()

    found = live.search("lion", 10, "en", None)

    assert [(hit["uri"], hit["type"]) for hit in found.hits] == [
        (LION, ANIMAL),
        (KEEPER_ANN, KEEPER),
    ]


def test_one_question_gives_the_types_of_all_the_hits_with_a_limit_and_a_short_bound(world):
    server, live = world()

    live.search("lion", 10, "en", None)

    [query] = _type_queries(server)
    assert f"<{LION}>" in query
    assert f"<{KEEPER_ANN}>" in query
    assert "?s a ?t" in query
    assert "LIMIT" in query
    assert "COUNT" not in query


def test_a_hit_with_several_types_has_the_first_as_its_type_and_all_of_them_listed(world):
    twice = [*INSTANCES, (LION, KEEPER, "Leo the Lion")]
    _server, live = world(_world(twice))

    [first, *_] = live.search("leo", 10, "en", None).hits

    assert first["type"] == ANIMAL
    assert first["types"] == [ANIMAL, KEEPER]


def test_a_search_within_a_type_knows_the_type_without_asking(world):
    server, live = world()

    found = live.search("lion", 10, "en", ANIMAL)

    assert [hit["type"] for hit in found.hits] == [ANIMAL]
    assert _type_queries(server) == []


def test_a_search_with_no_instance_hit_asks_no_type(world):
    server, live = world()

    live.search("anim", 10, "en", None)
    live.search("zzzzzz", 10, "en", None)

    assert _type_queries(server) == []


def test_a_declared_name_has_no_instance_type(world):
    _server, live = world()

    [hit] = live.search("anim", 10, "en", None).hits

    assert "type" not in hit


def test_hits_whose_types_could_not_be_had_are_still_given_and_it_is_said_regression(world):
    # Root cause (by design): the type is a second question; its failure must cost the types, never the hits.
    _server, live = world(_world(type_failure=True))

    found = live.search("lion", 10, "en", None)

    assert [hit["uri"] for hit in found.hits] == [LION, KEEPER_ANN]
    assert all("type" not in hit for hit in found.hits)
    assert found.complete is False
    assert found.not_read[0]["part"] == live_search.TYPES_PART
    assert "cannot unfold types" in found.not_read[0]["reason"]

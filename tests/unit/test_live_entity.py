"""One entity at an endpoint: its own triples first, the declared names as a fallback, and the cause when neither.

An entity is asked for by its exact address, the narrowest question there is. What the endpoint could not say is
told, and an unreachable endpoint is never answered as an unknown address.
"""

from __future__ import annotations

import re

import pytest

from ster import knowledge, live_entity
from ster import sparql_endpoint as ep
from tests.support.fake_endpoint import layered
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, NS, RDFS_LABEL, _table, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
COMMENT = "http://www.w3.org/2000/01/rdf-schema#comment"
SUBCLASS = "http://www.w3.org/2000/01/rdf-schema#subClassOf"
OWL_CLASS = "http://www.w3.org/2002/07/owl#Class"
LION = f"{NS}data/lion"
KEPT_BY = f"{NS}keptBy"
TRIPLES = {
    LION: [
        (RDF_TYPE, ANIMAL),
        (RDFS_LABEL, "Leo"),
        (COMMENT, "A big cat"),
        (KEPT_BY, f"{NS}data/ann"),
        (f"{NS}weight", "190"),
        (f"{NS}weight", "191"),
    ],
    ANIMAL: [(RDF_TYPE, OWL_CLASS), (SUBCLASS, f"{NS}Being"), (RDFS_LABEL, "Animal")],
}


def _world(triples=TRIPLES, *, failure: tuple[int, bytes] | None = None):
    def about_one_entity(query: str):
        found = re.search(r"SELECT \?p \?o WHERE \{ <([^>]+)> \?p \?o \}", query)
        if not found:
            return None
        if failure:
            return failure[0], "text/plain", failure[1]
        return _table(["p", "o"], [list(pair) for pair in triples.get(found.group(1), [])])

    return layered(about_one_entity, _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER]))


@pytest.fixture
def world(live_knowledge):
    return lambda reply=None: live_knowledge(reply or _world())


def test_an_entity_is_told_from_its_own_triples(world):
    _server, live = world()

    fiche = live.entity(LION, "en")

    assert fiche["source"] == "endpoint"
    assert fiche["kind"] == "individual"
    assert fiche["label"] == "Leo"
    assert fiche["labels"] == ["Leo"]
    assert fiche["descriptions"] == ["A big cat"]
    assert fiche["types"] == [ANIMAL]


def test_every_predicate_of_the_entity_comes_with_all_its_values(world):
    _server, live = world()

    properties = live.entity(LION, "en")["properties"]

    assert properties[f"{NS}weight"] == ["190", "191"]
    assert properties[KEPT_BY] == [f"{NS}data/ann"]


def test_a_class_is_told_with_its_parents(world):
    _server, live = world()

    fiche = live.entity(ANIMAL, "en")

    assert fiche["kind"] == "class"
    assert fiche["parents"] == [{"uri": f"{NS}Being", "label": "Being"}]


def test_the_children_are_unknown_at_an_endpoint_not_none_and_are_said_not_read(world):
    _server, live = world()

    fiche = live.entity(ANIMAL, "en")

    assert fiche["children"] is None
    assert "the children" in [part["part"] for part in fiche["not_read"]]
    assert fiche["complete"] is False


def test_the_question_is_one_subject_with_a_limit(world):
    server, live = world()

    live.entity(LION, "en")

    asked = [r["query"] for r in server.requests if f"<{LION}> ?p ?o" in r["query"]]
    assert asked == [f"SELECT ?p ?o WHERE {{ <{LION}> ?p ?o }} LIMIT {live_entity.PROPERTY_CAP}"]


def test_the_question_waits_no_longer_than_the_entity_bound(world, monkeypatch):
    seen: list[float] = []
    real = ep.query
    monkeypatch.setattr(
        ep, "query", lambda s, t, timeout: seen.append(timeout) or real(s, t, timeout)
    )
    _server, live = world()

    live.entity(LION, "en")

    assert live_entity.ENTITY_TIMEOUT_S in seen


def test_an_address_with_no_triples_that_is_declared_is_told_from_the_schema(world):
    _server, live = world(_world({}))

    fiche = live.entity(KEEPER, "en")

    assert fiche["source"] == "schema"
    assert fiche["kind"] == "class"


def test_an_address_with_no_triples_that_nobody_declared_is_unknown(world):
    _server, live = world(_world({}))

    assert live.entity(f"{NS}nobody", "en")["error"] == "unknown_uri"


def test_an_endpoint_that_failed_falls_back_to_the_schema_and_says_why(world):
    _server, live = world(_world(failure=(500, b"cannot unfold")))

    fiche = live.entity(KEEPER, "en")

    assert fiche["source"] == "schema"
    assert fiche["complete"] is False
    reasons = " ".join(part["reason"] for part in fiche["not_read"])
    assert "cannot unfold" in reasons


def test_an_endpoint_that_failed_is_never_answered_as_an_unknown_address_regression(world):
    # Root cause: an address the endpoint could not be asked about answered "unknown_uri", as if it did not exist.
    _server, live = world(_world(failure=(503, b"no available server")))

    answer = live.entity(f"{NS}nobody", "en")

    assert answer["error"] == "endpoint_error"
    assert "no available server" in answer["message"]


def test_a_file_tells_the_properties_of_an_entity_too(tmp_path):
    from ster.store import load  # noqa: PLC0415

    path = tmp_path / "zoo.ttl"
    path.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix z: <https://example.org/zoo#> .\n"
        'z:Animal a owl:Class ; z:note "a", "b" .\n'
    )

    fiche = knowledge.knowledge_of(load(path)).entity(ANIMAL, "en")

    assert sorted(fiche["properties"]["https://example.org/zoo#note"]) == ["a", "b"]


def test_a_live_sheet_is_written_with_short_names_whatever_was_asked_first(live_endpoint):
    from tests.support.mcp_calls import call_tool  # noqa: PLC0415

    _server, taxonomy = live_endpoint(_world())

    sheet = call_tool(taxonomy, "get_entity", uri=LION)

    assert sheet["uri"] == LION
    assert sheet["types"] == ["ster_zoo:Animal"]
    assert sheet["properties"]["ster_zoo:keptBy"] == [f"{NS}data/ann"]
    assert sheet["prefixes"]["ster_zoo"] == NS


def test_the_short_name_a_search_gave_asks_for_the_entity_regression(live_endpoint):
    # Root cause: a search answers a class as "ster_zoo:Animal", and the entity tool only knew whole addresses, so
    # the name an agent had just been given was an unknown address.
    from tests.support.mcp_calls import call_tool  # noqa: PLC0415

    _server, taxonomy = live_endpoint(_world())

    sheet = call_tool(taxonomy, "get_entity", uri="ster_zoo:Animal")

    assert sheet["uri"] == ANIMAL
    assert sheet["kind"] == "class"


def test_a_file_sheet_is_not_rewritten(tmp_path):
    from ster.store import load  # noqa: PLC0415
    from tests.support.mcp_calls import call_tool  # noqa: PLC0415

    path = tmp_path / "zoo.ttl"
    path.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix z: <https://example.org/zoo#> .\n"
        'z:Animal a owl:Class ; z:note "a" .\n'
    )

    sheet = call_tool(load(path), "get_entity", uri=ANIMAL)

    assert "https://example.org/zoo#note" in sheet["properties"]
    assert "prefixes" not in sheet

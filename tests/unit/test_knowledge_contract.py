"""A file and an endpoint answer the four knowledge tools with the same fields.

What differs between the two is how the knowledge is obtained and how complete it is, never the shape an agent
reads: a field one mode has and the other forgot fails here, not in front of an agent.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import knowledge, live_vocabulary
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

ENVELOPE = {"mode", "complete", "not_read"}
TTL = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix z: <https://example.org/zoo#> .\n"
    'z:Animal a owl:Class ; rdfs:label "Animal"@en .\n'
    'z:Keeper a owl:Class ; rdfs:label "Keeper"@en .\n'
    "z:keptBy a owl:ObjectProperty ; rdfs:domain z:Animal ; rdfs:range z:Keeper .\n"
)


@pytest.fixture(params=["file", "live"])
def know(request, tmp_path: Path):
    live_vocabulary.forget_all()
    if request.param == "file":
        from ster.store import load  # noqa: PLC0415

        path = tmp_path / "zoo.ttl"
        path.write_text(TTL)
        yield knowledge.knowledge_of(load(path))
        return
    server = FakeEndpoint(_zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER]), threaded=True)
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(server.url))
    try:
        yield knowledge.knowledge_of(taxonomy)
    finally:
        server.close()
        live_vocabulary.forget_all()


def test_the_mode_is_told_by_every_answer(know):
    expected = "file" if isinstance(know, knowledge.LocalKnowledge) else "live"

    answers = [
        know.overview("en"),
        know.vocabulary(),
        know.search("anim", 5, "en", None).as_dict(),
        know.entity(ANIMAL, "en"),
    ]

    assert all(answer["mode"] == expected for answer in answers)


def test_every_answer_says_whether_it_is_complete_and_what_was_not_read(know):
    answers = [know.overview("en"), know.vocabulary(), know.search("anim", 5, "en", None).as_dict()]

    for answer in answers:
        assert set(answer) >= ENVELOPE
        assert isinstance(answer["complete"], bool)
        assert isinstance(answer["not_read"], list)


def test_the_overview_has_the_same_count_keys_in_both_modes(know):
    counts = know.overview("en")["counts"]

    assert set(counts) == {"schemes", "concepts", "classes", "individuals", "properties"}


def test_the_vocabulary_has_the_same_sections_in_both_modes(know):
    assert {"types", "predicates", "links", "attributes", "examples"} <= set(know.vocabulary())


def test_a_search_names_what_was_searched(know):
    found = know.search("anim", 5, "en", None)

    assert found.searched
    assert [hit["uri"] for hit in found.hits] == [ANIMAL]


def test_an_entity_says_where_it_came_from(know):
    assert know.entity(ANIMAL, "en")["source"] in {"file", "endpoint", "schema"}


def test_a_name_nobody_has_is_unknown_in_both_modes(know):
    answer = know.entity("https://example.org/zoo#Nobody", "en")

    assert answer["error"] == "unknown_uri"


def test_the_declared_link_is_told_in_both_modes(know):
    links = know.vocabulary()["links"]

    assert any("keptBy" in link["predicate"] for link in links)
    assert any("Animal" in link["from"] and "Keeper" in link["to"] for link in links)

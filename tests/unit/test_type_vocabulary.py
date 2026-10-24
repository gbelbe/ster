"""The vocabulary of one type: what links to it, what describes it, an example, and what that example uses.

It is a view of the vocabulary an agent already has, so a file and an endpoint answer it the same way; the one
extra question is the triples of the example, which is how an agent learns which predicates the instances of a
type carry, not only which ones the schema declares.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import type_vocabulary
from ster.store import load
from tests.support.mcp_calls import call_tool
from tests.unit.test_knowledge_contract import TTL
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
XSD = "http://www.w3.org/2001/XMLSchema#"
LION = "https://example.org/zoo/data/lion"


def _ranked(local: str) -> dict[str, str]:
    """A type as the vocabulary ranks it: its address and the name a query writes."""
    return {"uri": f"{NS}{local}", "prefixed": f"z:{local}"}


VOCABULARY = {
    "mode": "live",
    "complete": True,
    "not_read": [],
    "types": [_ranked("Animal"), _ranked("Keeper")],
    "classes": [_ranked("Animal"), _ranked("Keeper"), _ranked("Food")],
    "links": [
        {"predicate": "z:keptBy", "from": "z:Animal", "to": "z:Keeper"},
        {"predicate": "z:eats", "from": "z:Animal", "to": "z:Food"},
        {"predicate": "z:employs", "from": "z:Zoo", "to": "z:Keeper"},
    ],
    "attributes": [
        {"predicate": "z:weight", "from": "z:Animal", "to": "xsd:integer"},
        {"predicate": "z:badge", "from": "z:Keeper", "to": "xsd:string"},
    ],
    "examples": {"z:Animal": LION},
    "namespaces": {"z": NS, "xsd": XSD},
}
SHEET = {"properties": {f"{NS}keptBy": ["x"], f"{NS}weight": ["190"], f"{NS}nickname": ["Leo"]}}


def _of(name, vocabulary=None, sheet=None):
    asked: list[str] = []

    def entity_of(uri: str):
        asked.append(uri)
        return sheet if sheet is not None else SHEET

    answer = type_vocabulary.of_type(vocabulary or VOCABULARY, entity_of, name)
    return answer, asked


def test_the_links_that_leave_and_reach_the_type_and_its_attributes_are_told():
    answer, _ = _of("z:Animal")

    assert answer["type"] == "z:Animal"
    assert [row["predicate"] for row in answer["links_from"]] == ["z:keptBy", "z:eats"]
    assert answer["links_to"] == []
    assert [row["predicate"] for row in answer["attributes"]] == ["z:weight"]


def test_the_links_that_reach_the_type_are_told_apart_from_those_that_leave_it():
    answer, _ = _of("z:Keeper")

    assert [row["predicate"] for row in answer["links_to"]] == ["z:keptBy", "z:employs"]
    assert answer["links_from"] == []
    assert [row["predicate"] for row in answer["attributes"]] == ["z:badge"]


@pytest.mark.parametrize("name", ["z:Animal", "Animal", "animal", f"{NS}Animal", f"<{NS}Animal>"])
def test_a_type_is_found_by_its_name_its_local_name_or_its_address(name):
    answer, _ = _of(name)

    assert answer["type"] == "z:Animal"


def test_a_class_with_no_instance_is_a_type_too():
    answer, asked = _of("Food")

    assert answer["type"] == "z:Food"
    assert answer["example"] is None
    assert answer["in_use"] is None
    assert asked == []


def test_the_example_and_the_predicates_it_uses_are_told_as_short_names():
    answer, asked = _of("Animal")

    assert answer["example"] == LION
    assert asked == [LION]
    assert answer["in_use"] == ["z:keptBy", "z:weight", "z:nickname"]


def test_a_type_with_no_example_says_the_predicates_in_use_are_unknown_and_why():
    answer, _ = _of("Food")

    assert answer["not_read"] == [
        {"part": type_vocabulary.IN_USE_PART, "reason": type_vocabulary.NO_EXAMPLE}
    ]
    assert answer["complete"] is False


def test_an_example_that_could_not_be_asked_leaves_the_predicates_unknown_with_the_cause():
    answer, _ = _of("Animal", sheet={"error": "endpoint_error", "message": "HTTP 503"})

    assert answer["in_use"] is None
    assert answer["not_read"][0]["part"] == type_vocabulary.IN_USE_PART
    assert "HTTP 503" in answer["not_read"][0]["reason"]
    assert answer["complete"] is False


def test_the_prefixes_of_the_names_given_are_told_and_only_those():
    answer, _ = _of("Animal")

    assert answer["prefixes"] == {"z": NS, "xsd": XSD}
    nothing = {**VOCABULARY, "links": [], "attributes": [], "examples": {}}
    assert _of("Animal", nothing)[0]["prefixes"] == {"z": NS}


def test_a_type_nobody_declared_is_unknown_with_the_closest_name():
    answer, asked = _of("Animl")

    assert answer == {"error": "unknown_type", "of": "Animl", "did_you_mean": "z:Animal"}
    assert asked == []


def test_a_type_far_from_every_name_has_no_suggestion():
    answer, _ = _of("Zzzzzzzz")

    assert answer == {"error": "unknown_type", "of": "Zzzzzzzz"}


def test_links_that_were_not_read_are_unknown_not_empty():
    unread = {**VOCABULARY, "links": None, "attributes": None}

    answer, _ = _of("Animal", unread)

    assert answer["links_from"] is None
    assert answer["links_to"] is None
    assert answer["attributes"] is None


def test_the_envelope_of_the_vocabulary_is_kept_and_what_it_did_not_read_is_carried_on():
    partial = {**VOCABULARY, "not_read": [{"part": "the classes", "reason": "HTTP 503"}]}

    answer, _ = _of("Animal", partial)

    assert answer["mode"] == "live"
    assert {"part": "the classes", "reason": "HTTP 503"} in answer["not_read"]
    assert answer["complete"] is False


def test_a_failure_of_the_vocabulary_is_passed_on_as_it_is():
    failed = {"error": "endpoint_error", "message": "HTTP 503"}

    assert _of("Animal", failed)[0] == failed


def test_an_endpoint_answers_the_tool_with_the_example_it_found(live_endpoint):
    _server, taxonomy = live_endpoint(_zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER]))

    answer = call_tool(taxonomy, "get_vocabulary", of="Animal")

    assert answer["type"] == "ster_zoo:Animal"
    assert [row["predicate"] for row in answer["links_from"]] == [
        "ster_zoo:keptBy",
        "ster_zoo:eats",
    ]
    assert answer["example"] == f"{ANIMAL}/instance"
    assert answer["mode"] == "live"


def test_a_file_answers_the_tool_with_the_same_fields(tmp_path: Path):
    path = tmp_path / "zoo.ttl"
    path.write_text(TTL + 'z:leo a z:Animal ; z:keptBy z:ann ; rdfs:label "Leo" .\n')

    answer = call_tool(load(path), "get_vocabulary", of="Animal")

    assert answer["type"] == "z:Animal"
    assert answer["mode"] == "file"
    assert set(answer) >= {"links_from", "links_to", "attributes", "example", "in_use", "not_read"}
    assert answer["example"] == "https://example.org/zoo#leo"
    assert "z:keptBy" in answer["in_use"]

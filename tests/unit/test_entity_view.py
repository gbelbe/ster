"""An entity sheet written with short names, and a short name taken back as the address it stands for.

The address of the entity, and of the entities its values point to, stay whole: they are what an agent hands back
to ask for the next sheet. What is shortened is what a reader reads: the predicates, the types, the vocabulary.
"""

from __future__ import annotations

import pytest

from ster import entity_view

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
DATA = "https://example.org/zoo/data/"
PREFIXES = {"z": NS, "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#"}
SHEET = {
    "uri": f"{DATA}lion",
    "kind": "individual",
    "label": "Leo",
    "labels": ["Leo"],
    "descriptions": [],
    "parents": [{"uri": f"{NS}Cat", "label": "Cat"}],
    "children": None,
    "types": [f"{NS}Animal"],
    "properties": {
        "http://www.w3.org/1999/02/22-rdf-syntax-ns#type": [f"{NS}Animal"],
        f"{NS}keptBy": [f"{DATA}ann"],
        f"{NS}weight": ["190", "https://example.org/other/x"],
    },
    "source": "endpoint",
    "not_read": [],
}


def test_the_predicates_and_the_types_are_written_with_the_prefixes():
    told = entity_view.shortened(SHEET, PREFIXES)

    assert told["types"] == ["z:Animal"]
    assert set(told["properties"]) == {"rdf:type", "z:keptBy", "z:weight"}
    assert told["properties"]["rdf:type"] == ["z:Animal"]


def test_the_address_of_the_entity_and_of_the_entities_it_points_to_stay_whole():
    told = entity_view.shortened(SHEET, PREFIXES)

    assert told["uri"] == f"{DATA}lion"
    assert told["properties"]["z:keptBy"] == [f"{DATA}ann"]
    assert told["parents"] == [{"uri": f"{NS}Cat", "label": "Cat"}]


def test_a_literal_and_an_address_in_no_known_namespace_are_left_as_they_are():
    told = entity_view.shortened(SHEET, PREFIXES)

    assert told["properties"]["z:weight"] == ["190", "https://example.org/other/x"]


def test_the_prefixes_that_were_used_are_told():
    told = entity_view.shortened(SHEET, PREFIXES)

    assert told["prefixes"] == {"z": NS, "rdf": PREFIXES["rdf"]}


def test_with_no_prefix_for_a_namespace_the_address_stays_whole_and_no_prefix_is_told():
    told = entity_view.shortened(SHEET, {})

    assert f"{NS}keptBy" in told["properties"]
    assert told["types"] == [f"{NS}Animal"]
    assert "prefixes" not in told


def test_the_sheet_given_is_not_changed():
    before = repr(SHEET)

    entity_view.shortened(SHEET, PREFIXES)

    assert repr(SHEET) == before


def test_a_failure_or_an_unknown_address_is_passed_on_as_it_is():
    assert entity_view.shortened({"error": "unknown_uri", "uri": "x"}, PREFIXES) == {
        "error": "unknown_uri",
        "uri": "x",
    }


def test_a_short_name_is_taken_back_as_the_address_it_stands_for():
    assert entity_view.expanded("z:Animal", PREFIXES) == f"{NS}Animal"


def test_an_address_a_name_with_an_unknown_prefix_and_a_name_in_angle_brackets_are_left_alone():
    assert entity_view.expanded(f"{NS}Animal", PREFIXES) == f"{NS}Animal"
    assert entity_view.expanded("q:Animal", PREFIXES) == "q:Animal"
    assert entity_view.expanded(f"<{NS}Animal>", PREFIXES) == f"{NS}Animal"

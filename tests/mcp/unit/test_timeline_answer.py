"""What the timeline tool answers: the dated moments, bounded, focused and linked."""

from __future__ import annotations

import tempfile
from pathlib import Path
from urllib.parse import quote

import pytest

from ster import mcp_context as mc
from ster import store
from ster.model import Taxonomy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

PREFIXES = """
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix ex:   <https://example.org/onto#> .
ex:Event a owl:Class ; rdfs:label "Event" .
"""
TWO_EVENTS = (
    PREFIXES
    + """
ex:first a owl:NamedIndividual, ex:Event ; rdfs:label "First" ; ex:on "2026-08-18"^^xsd:date .
ex:second a owl:NamedIndividual, ex:Event ; rdfs:label "Second" ; ex:on "2026-09-01"^^xsd:date .
"""
)
WITH_A_BLANK_DATE = (
    TWO_EVENTS
    + """
[] ex:on "2026-10-10"^^xsd:date .
"""
)
FIRST = "2026-08-18"
SECOND = "2026-09-01"
SERVER = ("http://127.0.0.1", 8765)
PAGE = "http://127.0.0.1:8765/views/timeline/"
FIRST_URI = "https://example.org/onto#first"
EVENT = "https://example.org/onto#Event"
NOBODY = "https://example.org/onto#nobody"
ITEMS, COUNT = "items", "count"
TWO_MOMENTS, ONE_MOMENT = 2, 1


def load(turtle: str) -> Taxonomy:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "dated.ttl"
        path.write_text(turtle, encoding="utf-8")
        return store.load(path)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _server(monkeypatch):
    monkeypatch.setattr("ster.api_server.load_server_config", lambda: SERVER)


def starts(answer) -> list[str]:
    return [item["start"] for item in answer[ITEMS]]


def test_a_file_with_no_dates_says_so_in_exactly_these_words():
    answer = mc.timeline(load(PREFIXES))

    assert answer == {
        ITEMS: [],
        COUNT: 0,
        "span": None,
        "url": "",
        "note": "no dates in this file",
    }


def test_every_dated_entity_is_a_moment_in_date_order_with_the_span_and_the_link():
    answer = mc.timeline(load(TWO_EVENTS))

    assert starts(answer) == [FIRST, SECOND]
    assert answer[COUNT] == TWO_MOMENTS
    assert answer["span"] == (FIRST, SECOND)
    assert answer["url"] == PAGE
    assert answer["truncated"] is False


def test_a_blank_node_that_is_dated_is_not_an_entity_of_the_timeline():
    answer = mc.timeline(load(WITH_A_BLANK_DATE))

    assert starts(answer) == [FIRST, SECOND]


def test_a_uri_narrows_the_timeline_to_the_dated_entities_that_are_it_or_point_to_it():
    answer = mc.timeline(load(TWO_EVENTS), EVENT)

    assert starts(answer) == [FIRST, SECOND]
    assert starts(mc.timeline(load(TWO_EVENTS), FIRST_URI)) == [FIRST]
    assert mc.timeline(load(TWO_EVENTS), NOBODY)[ITEMS] == []


def test_the_link_of_a_narrowed_timeline_names_the_focus():
    answer = mc.timeline(load(TWO_EVENTS), EVENT)

    assert answer["url"] == f"{PAGE}?focus={quote(EVENT)}"


def test_after_keeps_the_moments_on_or_after_it():
    taxonomy = load(TWO_EVENTS)

    assert starts(mc.timeline(taxonomy, after=SECOND)) == [SECOND]
    assert starts(mc.timeline(taxonomy, after="2999-01-01")) == []


def test_before_keeps_the_moments_on_or_before_it():
    taxonomy = load(TWO_EVENTS)

    assert starts(mc.timeline(taxonomy, before=FIRST)) == [FIRST]
    assert starts(mc.timeline(taxonomy, before="1900-01-01")) == []


def test_after_and_before_together_keep_the_range():
    answer = mc.timeline(load(TWO_EVENTS), after=FIRST, before=FIRST)

    assert starts(answer) == [FIRST]


def test_a_limit_cuts_the_moments_and_says_so_but_the_count_is_the_whole():
    answer = mc.timeline(load(TWO_EVENTS), limit=ONE_MOMENT)

    assert starts(answer) == [FIRST]
    assert answer[COUNT] == TWO_MOMENTS
    assert answer["truncated"] is True


def test_a_limit_below_one_still_returns_one_moment():
    answer = mc.timeline(load(TWO_EVENTS), limit=0)

    assert starts(answer) == [FIRST]

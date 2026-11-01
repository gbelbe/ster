"""The timeline tool: it passes the conformance suite, and says what it offers and why it refuses."""

from __future__ import annotations

import html
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest
import rdflib

from ster.result_profile import profile_of
from ster.viz_kit.testing import VizToolConformance
from ster.viz_timeline.timeline_html import DEFAULT_TIMELINE_QUERY
from ster.viz_timeline.tool import TimelineTool
from ster.viz_tool import ApiRequest, PageRequest, ViewRefused, ViewRequest

BASE = "https://ster.example.org"
AFTER = "after"
BEFORE = "before"
GROUP = "group"
CLASS = "class"
ITEMS = "items"
LABEL = "label"
NOT_A_DIMENSION = "not a dimension"
SPARQL = "SELECT ?month ?n WHERE { ?s ?p ?o }"


class TestTimeline(VizToolConformance):
    tool = "timeline"  # noqa: V107  # the conformance suite reads it


def _offer(columns, rows, **options):
    return TimelineTool().offer(profile_of(columns, rows), ViewRequest(SPARQL, BASE, options))


def test_a_date_column_is_offered_a_timeline() -> None:
    offer = _offer(["month", "n"], [["2024-01", "5"], ["2024-02", "7"]])
    link = urlsplit(offer.url)

    assert (offer.count, link.netloc, link.path) == (2, "ster.example.org", "/views/timeline/")
    assert parse_qs(link.query) == {"q": [SPARQL]}


def test_entities_are_offered_a_timeline_without_asking_whether_they_are_dated() -> None:
    assert _offer(["s"], [["https://example.org/a"], ["https://example.org/b"]]).url is not None


def test_the_options_the_caller_gave_travel_in_the_link() -> None:
    offer = _offer(
        ["month"], [["2024-01"]], after="2024", group=CLASS, fold="all", ignored="x", before=""
    )

    assert parse_qs(urlsplit(offer.url).query) == {
        "q": [SPARQL],
        AFTER: ["2024"],
        GROUP: [CLASS],
        "fold": ["all"],
    }


def test_names_alone_are_refused_with_what_would_fix_it() -> None:
    offer = _offer(["store"], [["A"], ["B"]])

    assert offer.url is None
    assert offer.reason is not None and "add a date column" in offer.reason


# ── the page and the data route ───────────────────────────────────────────────


EX = "https://example.org/"
UNPROCESSABLE = 422
BAD_REQUEST = 400
TURTLE = f"""\
@prefix ex: <{EX}> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:Story a rdfs:Class ; rdfs:label "Story" .
ex:a a ex:Story ; rdfs:label "Alpha" ; ex:due "2024-03-01"^^xsd:date .
ex:b a ex:Story ; rdfs:label "Beta" ; ex:due "2025-06-01"^^xsd:date .
ex:c a ex:Story ; rdfs:label "Gamma" .
"""


class _Data:
    def graph(self) -> rdflib.Graph:
        return rdflib.Graph().parse(data=TURTLE, format="turtle")


def _page(query=None, embed=False, data=None):
    return TimelineTool._page(PageRequest(query or {}, embed, data))


def _blob(page: str) -> dict:
    return json.loads(re.search(r"window\.__STER_TIMELINE__=(\{.*?\});</script>", page).group(1))


def _items(**body):
    return TimelineTool._items(ApiRequest(body), _Data())


def test_the_page_is_primed_with_the_query_it_was_given() -> None:
    page = _page({"q": "SELECT ?x WHERE { ?x ?p ?o }"})

    assert "SELECT ?x WHERE { ?x ?p ?o }" in page.replace("&#x27;", "'")


def test_without_a_query_the_page_starts_from_the_default_one() -> None:
    assert html.escape(DEFAULT_TIMELINE_QUERY.splitlines()[0], quote=True) in _page()


def test_a_focus_entity_primes_the_query_with_what_it_reaches() -> None:
    page = _page({"focus": EX + "a"}, data=_Data())

    assert f"&lt;{EX}a&gt;" in page


def test_a_focus_is_ignored_when_the_host_gave_no_data() -> None:
    assert f"&lt;{EX}a&gt;" not in _page({"focus": EX + "a"})


def test_the_page_opens_grouped_as_it_was_asked() -> None:
    blob = _blob(
        _page({AFTER: "2024", BEFORE: "2025-06", GROUP: CLASS, "lane": "none", "fold": "all"})
    )

    assert (blob[AFTER], blob[BEFORE], blob[GROUP], blob["lane"], blob["fold"]) == (
        "2024",
        "2025-06",
        CLASS,
        "none",
        "all",
    )


def test_the_page_asks_its_own_tool_for_the_dated_items_and_carries_no_token() -> None:
    blob = _blob(_page())

    assert blob["itemsUrl"] == "/views/timeline/api/items"
    assert "token" not in blob


def test_an_embedded_page_hides_its_chrome() -> None:
    assert _page(embed=True) != _page(embed=False)


@pytest.mark.parametrize(
    "query",
    [{AFTER: "yesterday"}, {BEFORE: "<script>"}, {GROUP: NOT_A_DIMENSION}, {"fold": "a b"}],
)
def test_a_page_asked_for_something_it_cannot_spell_is_refused_as_a_bad_request(query) -> None:
    with pytest.raises(ViewRefused) as refused:
        _page(query)

    assert refused.value.status == BAD_REQUEST


def test_the_data_route_dates_the_entities_it_is_given() -> None:
    answer = _items(uris=[EX + "a", EX + "b", EX + "c"])

    assert sorted(item[LABEL] for item in answer[ITEMS]) == ["Alpha", "Beta"]
    assert answer["span"] == ("2024-03-01", "2025-06-01")
    assert set(answer) == {ITEMS, "lanes", "swimlanes", "groupings", "span", "named"}


def test_the_data_route_keeps_only_the_moments_inside_the_bounds() -> None:
    answer = _items(uris=[EX + "a", EX + "b"], after="2025-01-01")

    assert [item[LABEL] for item in answer[ITEMS]] == ["Beta"]


def test_the_data_route_counts_the_names_it_could_date() -> None:
    assert _items(uris=[], labels=["Alpha", "Gamma"])["named"] == 1


def test_the_data_route_groups_into_swimlanes_on_request() -> None:
    answer = _items(uris=[EX + "a", EX + "b"], group_by=CLASS)

    assert [(lane[LABEL], lane["count"]) for lane in answer["swimlanes"]] == [("Story", 2)]


@pytest.mark.parametrize(
    "body",
    [
        {"uris": "not a list"},
        {"uris": [1]},
        {"labels": "x"},
        {AFTER: 5},
        {AFTER: "x" * 2001},
        {"group_by": NOT_A_DIMENSION},
        {"lane_by": NOT_A_DIMENSION},
    ],
)
def test_the_data_route_refuses_a_body_it_cannot_read_as_unprocessable(body) -> None:
    with pytest.raises(ViewRefused) as refused:
        _items(**body)

    assert refused.value.status == UNPROCESSABLE

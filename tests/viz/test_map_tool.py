"""The map tool: it passes the conformance suite, and says what it offers and why it refuses."""

from __future__ import annotations

import html
from urllib.parse import parse_qs, urlsplit

import pytest
import rdflib

from ster.result_profile import profile_of
from ster.viz_kit.testing import VizToolConformance
from ster.viz_map.geo_map_html import DEFAULT_MAP_QUERY
from ster.viz_map.tool import MapTool
from ster.viz_tool import ApiRequest, PageRequest, ViewRefused, ViewRequest

BASE = "https://ster.example.org"
SPARQL = "SELECT ?lat ?long WHERE { ?s ?p ?o }"
EX = "https://example.org/"
UNPROCESSABLE = 422
PLACES = "places"
LOCATE_URL = "/views/map/api/locate"
ALPHA = "Alpha"
FOCUS = "focus"


class TestMap(VizToolConformance):
    tool = "map"  # noqa: V107  # the conformance suite reads it


def _offer(columns, rows, **options):
    return MapTool().offer(profile_of(columns, rows), ViewRequest(SPARQL, BASE, options))


def test_coordinate_columns_are_offered_a_map() -> None:
    offer = _offer(["lat", "long"], [["48.1", "-1.7"], ["47.2", "-1.5"]])
    link = urlsplit(offer.url)

    assert (offer.count, link.netloc, link.path) == (2, "ster.example.org", "/views/map/")
    assert parse_qs(link.query) == {"q": [SPARQL]}


def test_entities_are_offered_a_map_without_asking_whether_they_have_a_location() -> None:
    assert _offer(["s"], [[EX + "a"], [EX + "b"]]).url is not None


def test_the_options_the_caller_gave_travel_in_the_link() -> None:
    offer = _offer(
        ["lat", "long"], [["48.1", "-1.7"]], show="all", focus=EX + "a", ignored="x", embed=""
    )

    assert parse_qs(urlsplit(offer.url).query) == {
        "q": [SPARQL],
        "show": ["all"],
        FOCUS: [EX + "a"],
    }


def test_names_alone_are_refused_with_what_would_fix_it() -> None:
    offer = _offer(["store"], [["A"], ["B"]])

    assert offer.url is None
    assert offer.reason is not None and "add coordinate columns" in offer.reason


# ── the page and the data route ───────────────────────────────────────────────

TURTLE = f"""\
@prefix ex: <{EX}> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix wgs: <http://www.w3.org/2003/01/geo/wgs84_pos#> .
ex:Shop a rdfs:Class ; rdfs:label "Shop" .
ex:a a ex:Shop ; rdfs:label "Alpha" ; wgs:lat "48.1" ; wgs:long "-1.7" .
ex:b a ex:Shop ; rdfs:label "Beta" ; wgs:lat "47.2" ; wgs:long "-1.5" .
ex:c a ex:Shop ; rdfs:label "Gamma" .
"""


class _Data:
    def graph(self) -> rdflib.Graph:
        return rdflib.Graph().parse(data=TURTLE, format="turtle")


def _page(query=None, embed=False, data=None):
    return MapTool._page(PageRequest(query or {}, embed, data))


def _locate(**body):
    return MapTool._locate(ApiRequest(body), _Data())


def _escaped(query: str) -> str:
    return html.escape(query, quote=True)


def test_the_page_is_primed_with_the_query_it_was_given() -> None:
    assert _escaped("SELECT ?x WHERE { ?x ?p ?o }").replace("&#x27;", "'") in _page(
        {"q": "SELECT ?x WHERE { ?x ?p ?o }"}
    ).replace("&#x27;", "'")


def test_without_a_query_the_page_starts_from_the_default_one() -> None:
    assert "LIMIT 5000" in _page() and "wktLiteral" in DEFAULT_MAP_QUERY


def test_a_focus_entity_primes_the_query_with_what_it_reaches() -> None:
    assert f"&lt;{EX}a&gt;" in _page({FOCUS: EX + "a"}, data=_Data())


def test_a_focus_is_ignored_when_the_host_gave_no_data() -> None:
    assert f"&lt;{EX}a&gt;" not in _page({FOCUS: EX + "a"})


def test_show_all_opens_the_page_drawing_every_result() -> None:
    assert _page({"show": "all"}) != _page({"show": "one"})


def test_the_page_asks_its_own_tool_for_the_places_and_carries_no_token() -> None:
    page = _page()

    assert f'const LOCATE_URL = "{LOCATE_URL}"' in page
    assert "const TOKEN = (document.querySelector('meta[name=\"ster-api-token\"]')" in page


def test_an_embedded_page_hides_its_chrome() -> None:
    assert _page(embed=True) != _page(embed=False)


def test_the_data_route_places_the_entities_it_is_given() -> None:
    answer = _locate(uris=[EX + "a", EX + "b", EX + "c"])
    by_label = {place["label"]: place for place in answer[PLACES]}

    assert set(answer) == {PLACES, "layers", "facets", "named"}
    assert (by_label[ALPHA]["lat"], by_label[ALPHA]["long"]) == (48.1, -1.7)
    assert by_label["Gamma"]["mapped"] is False


def test_the_data_route_leaves_out_a_uri_the_graph_does_not_know() -> None:
    assert _locate(uris=[EX + "absent"])[PLACES] == []


def test_the_data_route_counts_the_names_it_could_place() -> None:
    assert _locate(uris=[], labels=[ALPHA, "Gamma"])["named"] == 1


@pytest.mark.parametrize("body", [{"uris": "not a list"}, {"uris": [1]}, {"labels": "x"}])
def test_the_data_route_refuses_a_body_it_cannot_read_as_unprocessable(body) -> None:
    with pytest.raises(ViewRefused) as refused:
        _locate(**body)

    assert refused.value.status == UNPROCESSABLE

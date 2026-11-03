"""BDD step definitions for tests/features/api/map_and_timeline_data.feature."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.api import SSEBroadcaster, create_app
from ster.viz_discovery import build_registry

scenarios("../../features/api/map_and_timeline_data.feature")

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
LOCATE_ROUTE = "/views/map/api/locate"  # the map tool's data route
TIMELINE_ROUTE = "/views/timeline/api/items"  # the timeline tool's data route
PLACES = "https://example.org/geo#"
ROADMAP = "https://example.org/rm#"

PLACES_TTL = f"""\
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix geo:  <http://www.opengis.net/ont/geosparql#> .
@prefix wgs:  <http://www.w3.org/2003/01/geo/wgs84_pos#> .
@prefix ex:   <{PLACES}> .

ex:Place a owl:Class ; rdfs:label "Place"@en .
ex:Country a owl:Class ; rdfs:label "Country"@en ; rdfs:subClassOf ex:Place .
ex:City a owl:Class ; rdfs:label "City"@en ; rdfs:subClassOf ex:Place .
ex:Shop a owl:Class ; rdfs:label "Shop"@en ; rdfs:subClassOf ex:Place .
ex:within a owl:ObjectProperty ; rdfs:domain ex:Place ; rdfs:range ex:Place .

ex:Gaul a owl:NamedIndividual, ex:Country ; rdfs:label "Gaul"@en ;
    geo:asWKT "POLYGON((-4.8 47.3, -1.0 47.3, -1.0 48.9, -4.8 48.9, -4.8 47.3))"^^geo:wktLiteral .
ex:Withshop a owl:NamedIndividual, ex:City ; rdfs:label "Withshop"@en ; ex:within ex:Gaul ;
    wgs:lat "47.0" ; wgs:long "-2.0" .
ex:Noshop a owl:NamedIndividual, ex:City ; rdfs:label "Noshop"@en ; ex:within ex:Gaul .
ex:Forum a owl:NamedIndividual, ex:Shop ; rdfs:label "Forum"@en ; ex:within ex:Withshop ;
    wgs:lat "47.1" ; wgs:long "-2.1" .
"""

# (story, product, due date): three stories, two products, two quarters
_STORY_ROWS = [
    ("s1", "Checkout", "2026-03-01"),
    ("s2", "Checkout", "2026-04-01"),
    ("s3", "Search", "2026-05-01"),
]


def _roadmap_turtle() -> str:
    head = [
        f"@prefix ex: <{ROADMAP}> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        'ex:Story a owl:Class ; rdfs:label "Story" .',
    ]
    products = [
        f'ex:{name} rdfs:label "{name}" .' for name in sorted({row[1] for row in _STORY_ROWS})
    ]
    stories = [
        f'ex:{story} a ex:Story ; ex:product ex:{product} ; ex:due "{due}"^^xsd:date .'
        for story, product, due in _STORY_ROWS
    ]
    return "\n".join([*head, *products, *stories]) + "\n"


STORIES = [f"{ROADMAP}s{i}" for i in (1, 2, 3)]
PRODUCT_LINK = f"link:{ROADMAP}product"


@pytest.fixture
def ctx() -> dict:
    return {}


def _client_over(tmp_path, turtle: str) -> TestClient:
    path = tmp_path / "ontology.ttl"
    path.write_text(turtle, encoding="utf-8")
    app = create_app(
        store.load(path), TOKEN, SSEBroadcaster(), lambda _t: None, viz_registry=build_registry()
    )
    return TestClient(app)


# ── Given ─────────────────────────────────────────────────────────────────────


@given("an ontology of a shop in a city in a country")  # noqa: V103
def given_places(ctx: dict, tmp_path) -> None:
    ctx["client"] = _client_over(tmp_path, PLACES_TTL)


@given("a roadmap of three stories in two products")  # noqa: V103
def given_roadmap(ctx: dict, tmp_path) -> None:
    ctx["client"] = _client_over(tmp_path, _roadmap_turtle())


# ── When ──────────────────────────────────────────────────────────────────────


def _locate(ctx: dict, uri: str) -> None:
    response = ctx["client"].post(LOCATE_ROUTE, json={"uris": [uri]}, headers=AUTH)
    ctx["places"] = {place["label"]: place for place in response.json()["places"]}


@when("the map asks to place the shop")  # noqa: V103
def when_place_shop(ctx: dict) -> None:
    _locate(ctx, PLACES + "Forum")


@when("the map asks to place a city that has no shop and no shape")  # noqa: V103
def when_place_empty_city(ctx: dict) -> None:
    _locate(ctx, PLACES + "Noshop")


@when("the timeline asks for the three stories grouped by product")  # noqa: V103
def when_timeline_by_product(ctx: dict) -> None:
    response = ctx["client"].post(
        TIMELINE_ROUTE, json={"uris": STORIES, "group_by": PRODUCT_LINK}, headers=AUTH
    )
    ctx["timeline"] = response.json()


@when("the timeline page is opened on one story")  # noqa: V103
def when_timeline_page_on_story(ctx: dict) -> None:
    ctx["page"] = ctx["client"].get("/views/timeline/", params={"focus": STORIES[0]}).text


# ── Then ──────────────────────────────────────────────────────────────────────


@then("the city and the country come back beside the shop")  # noqa: V103
def then_context_places(ctx: dict) -> None:
    assert set(ctx["places"]) == {"Forum", "Withshop", "Gaul"}


@then("only the shop is marked as a result")  # noqa: V103
def then_only_shop_is_result(ctx: dict) -> None:
    assert {label: place["result"] for label, place in ctx["places"].items()} == {
        "Forum": True,
        "Withshop": False,
        "Gaul": False,
    }


@then("the places carry their depth in the hierarchy")  # noqa: V103
def then_depth(ctx: dict) -> None:
    places = ctx["places"]
    assert (places["Gaul"]["level"], places["Withshop"]["level"], places["Forum"]["level"]) == (
        0,
        1,
        2,
    )


@then("the city comes back unmapped")  # noqa: V103
def then_unmapped(ctx: dict) -> None:
    assert ctx["places"]["Noshop"]["mapped"] is False


@then(parsers.parse('the swimlanes are "{first}" with {a:d} and "{second}" with {b:d}'))  # noqa: V103
def then_swimlanes(ctx: dict, first: str, a: int, second: str, b: int) -> None:
    lanes = [(lane["label"], lane["count"]) for lane in ctx["timeline"]["swimlanes"]]
    assert lanes == [(first, a), (second, b)]


@then(parsers.parse("the stories sit in one lane of {count:d}"))  # noqa: V103
def then_one_lane(ctx: dict, count: int) -> None:
    lanes = ctx["timeline"]["lanes"]
    assert [lane["count"] for lane in lanes] == [count]


@then("the page carries a query asking for that story with its label")  # noqa: V103
def then_primed_query(ctx: dict) -> None:
    asked = f"VALUES ?thing {{ &lt;{STORIES[0]}&gt; }}"  # the page escapes the query it shows
    assert asked in ctx["page"]
    assert "OPTIONAL { ?thing rdfs:label ?name }" in ctx["page"]

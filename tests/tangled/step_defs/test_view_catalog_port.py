"""BDD step definitions for tests/features/tui/view_catalog_port.feature."""

from __future__ import annotations

import pytest
import rdflib
from pytest_bdd import given, parsers, scenarios, then

from ster.tui import view_catalog as front_end
from ster.view_catalog import ApiViews
from ster.viewer_server import ApiServerViewer

scenarios("../../features/tui/view_catalog_port.feature")

NS = "https://example.org/v#"
PLACE = NS + "Nantes"
THING = NS + "Idea"
TURTLE = f"""\
@prefix wgs: <http://www.w3.org/2003/01/geo/wgs84_pos#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
<{PLACE}> wgs:lat "47.21" ; wgs:long "-1.55" .
<{THING}> dcterms:created "1990-05-01"^^xsd:date .
"""
MAP = "map"
TIMELINE = "timeline"
GRAPH = "graph"
CATALOG = "catalog"  # where a scenario keeps the catalog it is asking
GRAPH_KEY = "graph"  # and the rdflib graph it asks about
SPARQL = "SELECT 1"
NOWHERE = ""


@pytest.fixture
def ctx() -> dict:
    return {}


@given("no view catalog is installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_none(ctx: dict) -> None:
    front_end.install(None)
    ctx[CATALOG] = front_end.current()


@given("the real view catalog is installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_real(ctx: dict) -> None:
    ctx[CATALOG] = ApiViews(ApiServerViewer())


@given("a graph with a place and a date")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_graph(ctx: dict) -> None:
    ctx[GRAPH_KEY] = rdflib.Graph().parse(data=TURTLE, format="turtle")


@given("an empty graph")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_empty(ctx: dict) -> None:
    ctx[GRAPH_KEY] = rdflib.Graph()


@then("the catalog lists no view")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_no_views(ctx: dict) -> None:
    assert ctx[CATALOG].names() == []


@then("it can draw nothing, reaches nothing and opens nowhere")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_nothing(ctx: dict) -> None:
    catalog = ctx[CATALOG]
    assert catalog.count(MAP, rdflib.Graph(), None) == 0
    assert catalog.has_any(MAP, rdflib.Graph()) is False
    assert catalog.reaches(MAP, rdflib.Graph(), PLACE) is False
    assert catalog.url(MAP, SPARQL) == NOWHERE


@then("the catalog lists the graph, the map and the timeline")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_lists(ctx: dict) -> None:
    assert ctx[CATALOG].names() == [GRAPH, MAP, TIMELINE]


@then(  # noqa: V103  # pytest-bdd step, collected by decorator
    parsers.parse(
        'the map opens at "{map_path}", the timeline at "{timeline_path}" and the graph at "{graph_path}"'
    )
)
def then_urls(ctx: dict, map_path: str, timeline_path: str, graph_path: str) -> None:
    catalog = ctx[CATALOG]
    assert map_path in catalog.url(MAP, SPARQL)
    assert timeline_path in catalog.url(TIMELINE, SPARQL, THING)
    assert graph_path in catalog.url(GRAPH, SPARQL)
    assert catalog.url(TIMELINE, SPARQL, THING).endswith("&focus=https%3A//example.org/v%23Idea")


@then("the map has something to draw and the timeline has something to draw")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_has_any(ctx: dict) -> None:
    assert ctx[CATALOG].has_any(MAP, ctx[GRAPH_KEY]) is True
    assert ctx[CATALOG].has_any(TIMELINE, ctx[GRAPH_KEY]) is True


@then("the place is reached by the map and not by the timeline")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_reaches(ctx: dict) -> None:
    assert ctx[CATALOG].reaches(MAP, ctx[GRAPH_KEY], PLACE) is True
    assert ctx[CATALOG].reaches(TIMELINE, ctx[GRAPH_KEY], PLACE) is False
    assert ctx[CATALOG].reaches(TIMELINE, ctx[GRAPH_KEY], THING) is True


@then("neither the map nor the timeline has anything to draw")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_empty(ctx: dict) -> None:
    assert ctx[CATALOG].has_any(MAP, ctx[GRAPH_KEY]) is False
    assert ctx[CATALOG].has_any(TIMELINE, ctx[GRAPH_KEY]) is False


@then(parsers.parse('the view "{view}" counts nothing, has nothing and opens nowhere'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_unknown(ctx: dict, view: str) -> None:
    catalog = ctx[CATALOG]
    assert catalog.count(view, rdflib.Graph(), None) == 0
    assert catalog.has_any(view, rdflib.Graph()) is False
    assert catalog.reaches(view, rdflib.Graph(), PLACE) is False
    assert catalog.url(view, SPARQL) == NOWHERE

"""BDD step definitions for tests/features/viz/map_tool.feature."""

from __future__ import annotations

import html
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster.api import SSEBroadcaster, create_app
from ster.result_profile import profile_of
from ster.viz_discovery import build_registry
from ster.viz_tool import ViewRequest
from tests.support.places_and_dates import NS, load_places_and_dates

scenarios("../../features/viz/map_tool.feature")

TOKEN = "test-token"
BASE = "https://ster.example.org"
MAP = "map"
OFFER = "offer"
RESPONSE = "response"
CLIENT = "client"
NANTES = NS + "Nantes"
LOCATE_ROUTE = "/views/map/api/locate"


@pytest.fixture
def ctx() -> dict:
    return {}


@given("a server with the viz tools it ships")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_server(ctx: dict) -> None:
    ctx["registry"] = build_registry()


@given("a server over an ontology with a located place")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_located(ctx: dict, tmp_path) -> None:
    taxonomy = load_places_and_dates(tmp_path)
    app = create_app(
        taxonomy, TOKEN, SSEBroadcaster(), lambda _t: None, viz_registry=build_registry()
    )
    ctx[CLIENT] = TestClient(app)


def _ask(ctx: dict, columns: list[str], rows: list[list[str]]) -> None:
    request = ViewRequest("SELECT * WHERE { ?s ?p ?o }", BASE)
    ctx[OFFER] = ctx["registry"].offers(profile_of(columns, rows), request)[MAP]


@when("the viz tools are asked about rows with a latitude and a longitude")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_coordinates(ctx: dict) -> None:
    _ask(ctx, ["lat", "long"], [["47.21", "-1.55"], ["48.39", "-4.49"]])


@when("the viz tools are asked about a list of names")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_names(ctx: dict) -> None:
    _ask(ctx, ["store"], [["Leroy"], ["Brico"]])


@when(parsers.parse('the client opens "{path}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def when_open(ctx: dict, path: str) -> None:
    ctx[RESPONSE] = ctx[CLIENT].get(path)


@when("the client opens the map on the located place")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_focus(ctx: dict) -> None:
    ctx[RESPONSE] = ctx[CLIENT].get("/views/map/", params={"focus": NANTES})


def _locate(ctx: dict, headers: dict[str, str]) -> None:
    ctx[RESPONSE] = ctx[CLIENT].post(LOCATE_ROUTE, json={"uris": [NANTES]}, headers=headers)


@when("the client asks the map for the located place with the token")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_locate_with_token(ctx: dict) -> None:
    _locate(ctx, {"Authorization": f"Bearer {TOKEN}"})


@when("the client asks the map for the located place without the token")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_locate_without_token(ctx: dict) -> None:
    _locate(ctx, {})


@then(parsers.parse('the map tool offers a link under "{path}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_link(ctx: dict, path: str) -> None:
    assert urlsplit(ctx[OFFER].url).path == path


@then("the map tool offers no link")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_no_link(ctx: dict) -> None:
    assert ctx[OFFER].url is None


@then(parsers.parse('the page asks "{route}" for its places'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_locate_url(ctx: dict, route: str) -> None:
    assert f'const LOCATE_URL = "{route}"' in ctx[RESPONSE].text


@then("the page is primed with a query over that place")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_primed(ctx: dict) -> None:
    assert html.escape(f"<{NANTES}>", quote=True) in ctx[RESPONSE].text


@then("one place comes back")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_one_place(ctx: dict) -> None:
    assert len(ctx[RESPONSE].json()["places"]) == 1

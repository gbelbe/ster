"""BDD step definitions for tests/features/viz/timeline_tool.feature."""

from __future__ import annotations

import html
import json
import re
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster.api import SSEBroadcaster, create_app
from ster.model import Taxonomy
from ster.result_profile import profile_of
from ster.viz_discovery import build_registry
from ster.viz_tool import ViewRequest
from tests.support.places_and_dates import NS, load_places_and_dates

scenarios("../../features/viz/timeline_tool.feature")

TOKEN = "test-token"
BASE = "https://ster.example.org"
TIMELINE = "timeline"
OFFER = "offer"
RESPONSE = "response"
CLIENT = "client"
NANTES = NS + "Nantes"
ITEMS_ROUTE = "/views/timeline/api/items"


@pytest.fixture
def ctx() -> dict:
    return {}


def _app(taxonomy: Taxonomy) -> TestClient:
    registry = build_registry()
    return TestClient(
        create_app(taxonomy, TOKEN, SSEBroadcaster(), lambda _t: None, viz_registry=registry)
    )


@given("a server with the viz tools it ships")  # noqa: V103
def given_server(ctx: dict) -> None:
    ctx["registry"] = build_registry()


@given("a server over an ontology with a dated place")  # noqa: V103
def given_dated(ctx: dict, tmp_path) -> None:
    ctx[CLIENT] = _app(load_places_and_dates(tmp_path))


def _ask(ctx: dict, columns: list[str], rows: list[list[str]]) -> None:
    request = ViewRequest("SELECT * WHERE { ?s ?p ?o }", BASE)
    ctx[OFFER] = ctx["registry"].offers(profile_of(columns, rows), request)[TIMELINE]


@when("the viz tools are asked about rows dated by month")  # noqa: V103
def when_dated_rows(ctx: dict) -> None:
    _ask(ctx, ["month", "n"], [["2024-01", "5"], ["2024-02", "7"]])


@when("the viz tools are asked about a list of names")  # noqa: V103
def when_names(ctx: dict) -> None:
    _ask(ctx, ["store"], [["Leroy"], ["Brico"]])


@when(parsers.parse('the client opens "{path}"'))  # noqa: V103
def when_open(ctx: dict, path: str) -> None:
    ctx[RESPONSE] = ctx[CLIENT].get(path)


@when("the client opens the timeline on the dated place")  # noqa: V103
def when_focus(ctx: dict) -> None:
    ctx[RESPONSE] = ctx[CLIENT].get("/views/timeline/", params={"focus": NANTES})


def _items(ctx: dict, headers: dict[str, str]) -> None:
    ctx[RESPONSE] = ctx[CLIENT].post(ITEMS_ROUTE, json={"uris": [NANTES]}, headers=headers)


@when("the client asks the timeline for the dated place with the token")  # noqa: V103
def when_items_with_token(ctx: dict) -> None:
    _items(ctx, {"Authorization": f"Bearer {TOKEN}"})


@when("the client asks the timeline for the dated place without the token")  # noqa: V103
def when_items_without_token(ctx: dict) -> None:
    _items(ctx, {})


@then(parsers.parse('the timeline tool offers a link under "{path}"'))  # noqa: V103
def then_link(ctx: dict, path: str) -> None:
    assert urlsplit(ctx[OFFER].url).path == path


@then(parsers.parse('the page asks "{route}" for its items'))  # noqa: V103
def then_items_url(ctx: dict, route: str) -> None:
    blob = re.search(r"window\.__STER_TIMELINE__=(\{.*?\});</script>", ctx[RESPONSE].text)
    assert json.loads(blob.group(1))["itemsUrl"] == route


@then("the page is primed with a query over that place")  # noqa: V103
def then_primed(ctx: dict) -> None:
    assert html.escape(f"<{NANTES}>", quote=True) in ctx[RESPONSE].text


@then("one item comes back")  # noqa: V103
def then_one_item(ctx: dict) -> None:
    assert len(ctx[RESPONSE].json()["items"]) == 1

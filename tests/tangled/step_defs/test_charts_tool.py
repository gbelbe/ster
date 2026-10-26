"""BDD step definitions for tests/features/viz/charts_tool.feature."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster.api import SSEBroadcaster, create_app
from ster.model import Taxonomy
from ster.result_profile import profile_of
from ster.viz_charts.tool import ASSETS
from ster.viz_discovery import build_registry
from ster.viz_tool import ViewRequest

scenarios("../../features/viz/charts_tool.feature")

TOKEN = "test-token"
BASE = "https://ster.example.org"
CHARTS = "charts"
OFFER = "offer"
RESPONSE = "response"
COUNTS = (["brand", "n"], [["Leroy", "30"], ["Brico", "13"], ["Obi", "4"]])
NAMES = (["store"], [["Leroy"], ["Brico"]])


@pytest.fixture
def ctx() -> dict:
    return {}


@given("a server with the viz tools it ships")  # noqa: V103
def given_server(ctx: dict) -> None:
    registry = build_registry()
    ctx["registry"] = registry
    app = create_app(Taxonomy(), TOKEN, SSEBroadcaster(), lambda _t: None, viz_registry=registry)
    ctx["client"] = TestClient(app)


def _ask(ctx: dict, columns: list[str], rows: list[list[str]]) -> None:
    request = ViewRequest("SELECT * WHERE { ?s ?p ?o }", BASE)
    ctx[OFFER] = ctx["registry"].offers(profile_of(columns, rows), request)[CHARTS]


@when("the viz tools are asked about a count of stores per brand")  # noqa: V103
def when_counts(ctx: dict) -> None:
    _ask(ctx, *COUNTS)


@when("the viz tools are asked about a list of store names")  # noqa: V103
def when_names(ctx: dict) -> None:
    _ask(ctx, *NAMES)


@when(parsers.parse('the client opens "{path}"'))  # noqa: V103
def when_open(ctx: dict, path: str) -> None:
    ctx[RESPONSE] = ctx["client"].get(path)


@then(parsers.parse('the charts tool offers a link under "{path}"'))  # noqa: V103
def then_link(ctx: dict, path: str) -> None:
    assert urlsplit(ctx[OFFER].url).path == path


@then(parsers.parse('the link starts from "{kind}"'))  # noqa: V103
def then_starts_from(ctx: dict, kind: str) -> None:
    assert parse_qs(urlsplit(ctx[OFFER].url).query)["chart"] == [kind]


@then("the charts tool offers no link")  # noqa: V103
def then_no_link(ctx: dict) -> None:
    assert ctx[OFFER].url is None
    assert ctx[OFFER].reason


@then(parsers.parse("the response status is {status:d}"))  # noqa: V103
def then_status(ctx: dict, status: int) -> None:
    assert ctx[RESPONSE].status_code == status


@then("the page carries the API token")  # noqa: V103
def then_token(ctx: dict) -> None:
    assert f'<meta name="ster-api-token" content="{TOKEN}">' in ctx[RESPONSE].text


@then("the page loads its scripts from the server")  # noqa: V103
def then_scripts(ctx: dict) -> None:
    page = ctx[RESPONSE].text
    for name in ("chart.umd.min.js", "charts_core.js", "charts.js"):
        assert f'src="/views/charts/assets/{name}"' in page


@then("the body is the vendored Chart.js")  # noqa: V103
def then_vendored(ctx: dict) -> None:
    manifest = json.loads(Path(ASSETS, "vendored.json").read_text(encoding="utf-8"))
    served = hashlib.sha512(ctx[RESPONSE].content).digest().hex()
    shipped = hashlib.sha512(Path(ASSETS, manifest["chart.js"]["file"]).read_bytes()).digest().hex()
    assert served == shipped
    assert manifest["chart.js"]["version"] == "4.4.1"

"""BDD step definitions for the capabilities scenarios."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster import server_settings
from ster.api import SSEBroadcaster, create_app
from ster.viz_discovery import build_registry
from tests.support.fake_viz import FakeTool
from tests.support.places_and_dates import load_places_and_dates

scenarios("../../features/api/capabilities.feature")

TOKEN = "test-token"
INSTALLED, RESPONSE = "installed", "response"


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    path = tmp_path / "server_config.json"
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", path)
    return {"tmp": tmp_path, "config": path}


@given(parsers.parse('a server with the viz tools "{first}" and "{second}" installed'))  # noqa: V103
def given_installed(ctx, first, second):
    ctx[INSTALLED] = [FakeTool(first, first), FakeTool(second, second)]


@given(parsers.parse('the setting enables only "{name}"'))  # noqa: V103
def given_setting(ctx, name):
    ctx["config"].write_text(json.dumps({"viz": {"enabled": [name]}}))


def _ask(ctx, headers):
    app = create_app(
        load_places_and_dates(ctx["tmp"]),
        TOKEN,
        SSEBroadcaster(),
        lambda _t: None,
        viz_registry=build_registry(ctx[INSTALLED]),
    )
    ctx[RESPONSE] = TestClient(app).get("/api/capabilities", headers=headers)


@when("a client asks for the capabilities with the token")  # noqa: V103
def when_with_token(ctx):
    _ask(ctx, {"Authorization": f"Bearer {TOKEN}"})


@when("a client asks for the capabilities without the token")  # noqa: V103
def when_without_token(ctx):
    _ask(ctx, {})


def _listed(ctx):
    return [t["name"] for t in ctx[RESPONSE].json()["viz_tools"]]


@then(parsers.parse('the capabilities list "{name}"'))  # noqa: V103
def then_lists(ctx, name):
    assert name in _listed(ctx)


@then(parsers.parse('the capabilities do not list "{name}"'))  # noqa: V103
def then_not_listed(ctx, name):
    assert name not in _listed(ctx)


@then("the server answers that the client is not authorised")  # noqa: V103
def then_unauthorised(ctx):
    assert ctx[RESPONSE].status_code == 401  # noqa: PLR2004

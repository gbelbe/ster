"""BDD step definitions for tests/features/viz/page_host.feature."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster.api import SSEBroadcaster, create_app
from ster.model import Taxonomy
from ster.viz_registry import VizRegistry
from tests.support.fake_viz import FakeTool

scenarios("../../features/viz/page_host.feature")

TOKEN = "test-token"


@pytest.fixture
def ctx() -> dict:
    return {}


def _server(registry: VizRegistry) -> TestClient:
    app = create_app(Taxonomy(), TOKEN, SSEBroadcaster(), lambda _t: None, viz_registry=registry)
    return TestClient(app)


@given(parsers.parse('a server with the viz tool "{name}" installed'))  # noqa: V103
def given_installed(ctx: dict, name: str) -> None:
    ctx["client"] = _server(VizRegistry([FakeTool(name)]))


@given(parsers.parse('a server with the viz tool "{name}" installed but turned off'))  # noqa: V103
def given_turned_off(ctx: dict, name: str) -> None:
    ctx["client"] = _server(VizRegistry([FakeTool(name)], enabled=[]))


@given("a server with no viz tool installed")  # noqa: V103
def given_none(ctx: dict) -> None:
    ctx["client"] = _server(VizRegistry(()))


@when(parsers.parse('the client opens "{path}"'))  # noqa: V103
def when_open(ctx: dict, path: str) -> None:
    ctx["response"] = ctx["client"].get(path)


@then(parsers.parse("the response status is {status:d}"))  # noqa: V103
def then_status(ctx: dict, status: int) -> None:
    assert ctx["response"].status_code == status


@then("the page is the one the tool drew")  # noqa: V103
def then_page(ctx: dict) -> None:
    assert (
        ctx["response"].text
        == '<meta name="ster-api-token" content="' + TOKEN + '"><p>charts False</p>'
    )

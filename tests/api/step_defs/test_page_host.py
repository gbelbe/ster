"""BDD step definitions for tests/features/viz/page_host.feature."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from ster.api import SSEBroadcaster, create_app
from ster.model import RDFClass, Taxonomy
from ster.reload_notice import script_tag
from ster.viz_registry import VizRegistry
from ster.viz_tool import ViewRefused
from tests.support.fake_viz import FakeTool


class _DataTool(FakeTool):
    """A tool whose data route counts the triples of the session."""

    def mount(self, host) -> None:
        host.api("/count", lambda request, data: {"triples": len(data.graph())})

        def refuse(request, data):
            raise ViewRefused("nothing to see", status=422)

        host.api("/refuse", refuse)


scenarios("../../features/viz/page_host.feature")

TOKEN = "test-token"
NS = "https://example.org/onto#"
RESPONSE = "response"
CLIENT = "client"


@pytest.fixture
def ctx() -> dict:
    return {}


def _server(registry: VizRegistry) -> TestClient:
    app = create_app(Taxonomy(), TOKEN, SSEBroadcaster(), lambda _t: None, viz_registry=registry)
    return TestClient(app)


@given(parsers.parse('a server with the viz tool "{name}" installed'))  # noqa: V103
def given_installed(ctx: dict, name: str) -> None:
    ctx[CLIENT] = _server(VizRegistry([FakeTool(name)]))


@given(parsers.parse('a server with the viz tool "{name}" installed but turned off'))  # noqa: V103
def given_turned_off(ctx: dict, name: str) -> None:
    ctx[CLIENT] = _server(VizRegistry([FakeTool(name)], enabled=[]))


@given("a server with no viz tool installed")  # noqa: V103
def given_none(ctx: dict) -> None:
    ctx[CLIENT] = _server(VizRegistry(()))


@when(parsers.parse('the client opens "{path}"'))  # noqa: V103
def when_open(ctx: dict, path: str) -> None:
    ctx[RESPONSE] = ctx[CLIENT].get(path)


@then(parsers.parse("the response status is {status:d}"))  # noqa: V103
def then_status(ctx: dict, status: int) -> None:
    assert ctx[RESPONSE].status_code == status


@then("the page is the one the tool drew")  # noqa: V103
def then_page(ctx: dict) -> None:
    assert (
        ctx[RESPONSE].text
        == '<meta name="ster-api-token" content="'
        + TOKEN
        + '"><p>charts False</p>'
        + script_tag(TOKEN, live=False)  # the page offers to reload when ster reloads the ontology
    )


@given(parsers.parse('a server with the viz tool "{name}" installed with a data route'))  # noqa: V103
def given_data_route(ctx: dict, name: str) -> None:
    taxonomy = Taxonomy()
    taxonomy.owl_classes[NS + "Dog"] = RDFClass(uri=NS + "Dog")
    ctx[CLIENT] = TestClient(
        create_app(
            taxonomy,
            TOKEN,
            SSEBroadcaster(),
            lambda _t: None,
            viz_registry=VizRegistry([_DataTool(name)]),
        )
    )


@when(parsers.parse('the client posts to "{path}" with the token'))  # noqa: V103
def when_post_with_token(ctx: dict, path: str) -> None:
    ctx[RESPONSE] = ctx[CLIENT].post(path, json={}, headers={"Authorization": f"Bearer {TOKEN}"})


@when(parsers.parse('the client posts to "{path}" without the token'))  # noqa: V103
def when_post_without_token(ctx: dict, path: str) -> None:
    ctx[RESPONSE] = ctx[CLIENT].post(path, json={})


@then("the answer counts the triples the tool could read")  # noqa: V103
def then_counts(ctx: dict) -> None:
    assert ctx[RESPONSE].json()["triples"] > 0


@then(parsers.parse('the answer says "{detail}"'))  # noqa: V103
def then_says(ctx: dict, detail: str) -> None:
    assert ctx[RESPONSE].json() == {"detail": detail}

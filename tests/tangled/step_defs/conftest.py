"""Shared fixtures for BDD step definitions."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, then

from tests.support.places_and_dates import load_places_and_dates


@pytest.fixture  # noqa: V103  # pytest fixture, found by name
def ask_fn():
    """Default ask_fn — always confirms. Overridden per-scenario by Given steps."""
    return lambda _: True


@pytest.fixture  # noqa: V103  # pytest fixture, found by name
def api_client():
    """A client on a running ster API over a one-class taxonomy (token "tok")."""
    from fastapi.testclient import TestClient

    from ster.api import SSEBroadcaster, create_app
    from ster.model import Label, LabelType, RDFClass, Taxonomy
    from ster.viz_discovery import build_registry

    ns = "https://example.org/onto#"
    tax = Taxonomy()
    tax.namespace_bindings[""] = ns
    tax.owl_classes[ns + "Thing"] = RDFClass(
        uri=ns + "Thing", labels=[Label(lang="en", value="Thing", type=LabelType.PREF)]
    )
    app = create_app(
        tax, "tok", SSEBroadcaster(), save_fn=lambda _t: None, viz_registry=build_registry()
    )
    return TestClient(app)


@given(parsers.parse("a graph with {count:d} concepts"))  # noqa: V103
def graph_with_concepts(ctx, count):
    """A model-only SKOS graph of *count* concepts, kept in the scenario's ``ctx`` as ``taxonomy``."""
    from ster.model import Concept, Label, LabelType, Taxonomy

    namespace = "https://example.org/zoo#"
    tax = Taxonomy()
    tax.ontology_uri = "https://example.org/zoo"  # noqa: V101  # the model reads it when it serialises
    for i in range(count):
        uri = f"{namespace}C{i}"
        tax.concepts[uri] = Concept(
            uri=uri, labels=[Label(lang="en", value=f"C{i}", type=LabelType.PREF)]
        )
    ctx["taxonomy"] = tax


# ── steps the viz tools' scenarios share: they keep the offer and the response in ctx["offer"] and ctx["response"] ──

API_TOKEN = "test-token"


@then(parsers.parse("the {tool} tool offers no link"))  # noqa: V103
def tool_offers_no_link(ctx, tool):  # noqa: V107  # the step pattern fills it in; the body needs only ctx
    assert ctx["offer"].url is None
    assert ctx["offer"].reason


@then(parsers.parse("the response status is {status:d}"))  # noqa: V103
def response_status_is(ctx, status):
    assert ctx["response"].status_code == status


@then("the page carries the API token")  # noqa: V103
def page_carries_the_token(ctx):
    assert f'<meta name="ster-api-token" content="{API_TOKEN}">' in ctx["response"].text


@pytest.fixture
def ctx() -> dict:
    return {}


@given("a server with the viz tools it ships")  # noqa: V103
def server_with_the_shipped_tools(ctx):
    from ster.viz_discovery import build_registry

    ctx["registry"] = build_registry()


@given("a server over an ontology with a located place")  # noqa: V103
def server_over_a_located_place(ctx, tmp_path):
    from fastapi.testclient import TestClient

    from ster.api import SSEBroadcaster, create_app
    from ster.viz_discovery import build_registry

    app = create_app(
        load_places_and_dates(tmp_path),
        API_TOKEN,
        SSEBroadcaster(),
        lambda _t: None,
        viz_registry=build_registry(),
    )
    ctx["client"] = TestClient(app)

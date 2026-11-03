"""Steps and fixtures that start the web app: a client on a running API, a server with the shipped viz tools."""

from __future__ import annotations

import pytest
from pytest_bdd import given

from tests.support.places_and_dates import load_places_and_dates
from tests.support.steps_common import API_TOKEN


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

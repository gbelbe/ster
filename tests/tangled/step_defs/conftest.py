"""Shared fixtures for BDD step definitions."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers


@pytest.fixture
def ask_fn():
    """Default ask_fn — always confirms. Overridden per-scenario by Given steps."""
    return lambda _: True


@pytest.fixture
def api_client():
    """A client on a running ster API over a one-class taxonomy (token "tok")."""
    from fastapi.testclient import TestClient

    from ster.api import SSEBroadcaster, create_app
    from ster.model import Label, LabelType, RDFClass, Taxonomy

    ns = "https://example.org/onto#"
    tax = Taxonomy()
    tax.namespace_bindings[""] = ns
    tax.owl_classes[ns + "Thing"] = RDFClass(
        uri=ns + "Thing", labels=[Label(lang="en", value="Thing", type=LabelType.PREF)]
    )
    return TestClient(create_app(tax, "tok", SSEBroadcaster(), save_fn=lambda _t: None))


@given(parsers.parse("a graph with {count:d} concepts"))  # noqa: V103
def graph_with_concepts(ctx, count):
    """A model-only SKOS graph of *count* concepts, kept in the scenario's ``ctx`` as ``taxonomy``."""
    from ster.model import Concept, Label, LabelType, Taxonomy

    namespace = "https://example.org/zoo#"
    tax = Taxonomy()
    tax.ontology_uri = "https://example.org/zoo"
    for i in range(count):
        uri = f"{namespace}C{i}"
        tax.concepts[uri] = Concept(
            uri=uri, labels=[Label(lang="en", value=f"C{i}", type=LabelType.PREF)]
        )
    ctx["taxonomy"] = tax

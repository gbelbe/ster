"""Steps and fixtures the scenarios of every brick share: the scenario context and what a response looks like."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, then

API_TOKEN = "test-token"


@pytest.fixture  # noqa: V103  # pytest fixture, found by name
def ask_fn():
    """Default ask_fn — always confirms. Overridden per-scenario by Given steps."""
    return lambda _: True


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

"""BDD step definitions for tests/features/mcp/live_schema_read.feature."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when
from rdflib.namespace import OWL, RDF

from ster import live_schema
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint
from tests.support.live_schema_parts import MOMENT, _serve, a_budget_only_the_hanging_part_can_spend

scenarios("../../features/mcp/live_schema_read.feature")

SCHEMA_PART_COUNT = 8


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> Any:
    state: dict[str, Any] = {"monkeypatch": monkeypatch, "servers": []}
    yield state
    for server in state["servers"]:
        server.close()


def _keep(ctx: dict[str, Any], server: FakeEndpoint) -> FakeEndpoint:
    ctx["servers"].append(server)
    ctx["server"] = server
    return server


def _read(ctx: dict[str, Any]) -> None:
    try:
        ctx["snapshot"] = ep.load(EndpointSource(ctx["server"].url, live=True))
        ctx["taxonomy"] = ctx["snapshot"].taxonomy
    except ep.EndpointAuthError as exc:
        ctx["refusal"] = str(exc)


@given("an endpoint holding classes, properties and a concept scheme")  # noqa: V103
def holding(ctx: dict[str, Any]) -> None:
    _keep(ctx, _serve())


@given("an endpoint whose object property question never answers in time")  # noqa: V103
def object_properties_hang(ctx: dict[str, Any]) -> None:
    a_budget_only_the_hanging_part_can_spend(ctx["monkeypatch"])
    _keep(ctx, _serve(slow_for=[str(OWL.ObjectProperty)]))


@given("an endpoint where every schema question takes a moment")  # noqa: V103
def everything_slow(ctx: dict[str, Any]) -> None:
    ctx["tracker"] = {"inflight": 0, "peak": 0}
    slow = [str(OWL.Class), str(OWL.ObjectProperty), str(RDF.Property), ""]
    _keep(ctx, _serve(slow_for=slow, tracker=ctx["tracker"], lag=MOMENT))


@given("an endpoint that refuses the login on the schema question")  # noqa: V103
def refuses(ctx: dict[str, Any]) -> None:
    _keep(ctx, _serve(refuse_for=[str(OWL.Class)]))


@when("a live session reads the schema")  # noqa: V103
def read_schema(ctx: dict[str, Any]) -> None:
    _read(ctx)


@then("the classes, the properties and the schemes each had a query of their own")  # noqa: V103
def own_queries(ctx: dict[str, Any]) -> None:
    sent = [r["query"] for r in ctx["server"].requests]
    for term in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty):
        assert sum(f"<{term}>" in q for q in sent) == 1
    assert len(sent) == SCHEMA_PART_COUNT


@then("the model holds all of them")  # noqa: V103
def model_holds(ctx: dict[str, Any]) -> None:
    assert ctx["taxonomy"].owl_classes
    assert ctx["taxonomy"].owl_properties
    assert ctx["snapshot"].note is None


@then("the classes and schemes are in the model")  # noqa: V103
def classes_in_model(ctx: dict[str, Any]) -> None:
    assert ctx["taxonomy"].owl_classes


@then("the session says the object properties could not be read, and why")  # noqa: V103
def says_missing(ctx: dict[str, Any]) -> None:
    note = ctx["snapshot"].note or ""
    assert "the object properties" in note
    assert "did not answer within" in note


@then("no more questions were in flight than the usual number")  # noqa: V103
def few_in_flight(ctx: dict[str, Any]) -> None:
    assert 1 < ctx["tracker"]["peak"] <= live_schema.PART_WORKERS


@then("the ontology header was asked before the other properties")  # noqa: V103
def header_first(ctx: dict[str, Any]) -> None:
    sent = [r["query"] for r in ctx["server"].requests]
    header = next(i for i, q in enumerate(sent) if f"<{OWL.Ontology}>" in q)
    other = next(i for i, q in enumerate(sent) if f"<{RDF.Property}>" in q)
    assert header < other


@then("the session is refused")  # noqa: V103
def refused(ctx: dict[str, Any]) -> None:
    assert "refusal" in ctx

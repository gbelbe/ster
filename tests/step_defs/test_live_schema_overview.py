"""BDD step definitions for tests/features/mcp/live_schema_overview.feature."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when
from rdflib.namespace import OWL, RDF

from ster import live_schema, mcp_context
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests._fake_endpoint import FakeEndpoint
from tests.unit.test_graph_overview_live import SCHEMA_CLASSES, SCHEMA_PROPERTIES, _construct_fails
from tests.unit.test_live_schema_parts import BRIEF_BUDGET, _serve
from tests.unit.test_live_session import _endpoint_answering

scenarios("../features/mcp/live_schema_overview.feature")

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
    ctx["monkeypatch"].setattr(live_schema, "SCHEMA_BUDGET_S", BRIEF_BUDGET)
    _keep(ctx, _serve(slow_for=[str(OWL.ObjectProperty)]))


@given("an endpoint where every schema question takes a moment")  # noqa: V103
def everything_slow(ctx: dict[str, Any]) -> None:
    ctx["tracker"] = {"inflight": 0, "peak": 0}
    slow = [str(OWL.Class), str(OWL.ObjectProperty), str(RDF.Property), ""]
    _keep(ctx, _serve(slow_for=slow, tracker=ctx["tracker"]))


@given("an endpoint that refuses the login on the schema question")  # noqa: V103
def refuses(ctx: dict[str, Any]) -> None:
    _keep(ctx, _serve(refuse_for=[str(OWL.Class)]))


@given("a live session on an endpoint with a schema")  # noqa: V103
def session_with_schema(ctx: dict[str, Any]) -> None:
    _keep(ctx, _endpoint_answering())
    _read(ctx)


@given("a live session on an endpoint with a schema and individuals")  # noqa: V103
def session_with_individuals(ctx: dict[str, Any]) -> None:
    session_with_schema(ctx)


@given("a live session whose schema could not be read")  # noqa: V103
def session_unreadable(ctx: dict[str, Any]) -> None:
    _keep(ctx, _construct_fails())
    _read(ctx)


@given("a live session whose object property question timed out")  # noqa: V103
def session_partly_read(ctx: dict[str, Any]) -> None:
    object_properties_hang(ctx)
    _read(ctx)


@when("a live session reads the schema")  # noqa: V103
def read_schema(ctx: dict[str, Any]) -> None:
    _read(ctx)


@when("an agent asks for the overview")  # noqa: V103
def ask_overview(ctx: dict[str, Any]) -> None:
    ctx["sent_before"] = len(ctx["server"].requests)
    ctx["overview"] = mcp_context.overview(ctx["taxonomy"])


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
    assert ctx["taxonomy"]._ster_live_schema.complete


@then("the classes and schemes are in the model")  # noqa: V103
def classes_in_model(ctx: dict[str, Any]) -> None:
    assert ctx["taxonomy"].owl_classes
    assert "the OWL classes" in ctx["taxonomy"]._ster_live_schema.read


@then("the session says the object properties could not be read, and why")  # noqa: V103
def says_missing(ctx: dict[str, Any]) -> None:
    assert "the object properties" in dict(ctx["taxonomy"]._ster_live_schema.missing)
    assert "did not answer within" in (ctx["snapshot"].note or "")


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


@then("the overview says the mode is live")  # noqa: V103
def mode_live(ctx: dict[str, Any]) -> None:
    assert ctx["overview"]["mode"] == "live"


@then("no request reached the endpoint")  # noqa: V103
def no_request(ctx: dict[str, Any]) -> None:
    assert len(ctx["server"].requests) == ctx["sent_before"]


@then("the number of individuals and of triples are unknown, not zero")  # noqa: V103
def unknown(ctx: dict[str, Any]) -> None:
    assert ctx["overview"]["counts"]["individuals"] is None
    assert ctx["overview"]["graph"]["triples"] is None


@then("the classes and properties are counted from the schema")  # noqa: V103
def counted(ctx: dict[str, Any]) -> None:
    assert ctx["overview"]["counts"]["classes"] == SCHEMA_CLASSES
    assert ctx["overview"]["counts"]["properties"] == SCHEMA_PROPERTIES


@then("the overview says the schema is incomplete and names what is missing")  # noqa: V103
def incomplete(ctx: dict[str, Any]) -> None:
    schema = ctx["overview"]["schema"]
    assert schema["complete"] is False
    assert schema["missing"]


@then("it does not present zero counts as the content of the endpoint")  # noqa: V103
def no_false_zero(ctx: dict[str, Any]) -> None:
    assert "a zero is not a measure of the endpoint" in ctx["overview"]["schema"]["message"]


@then("the overview marks its counts as incomplete")  # noqa: V103
def marks_incomplete(ctx: dict[str, Any]) -> None:
    schema = ctx["overview"]["schema"]
    assert schema["complete"] is False
    assert "at least" in schema["message"]

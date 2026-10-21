"""BDD step definitions for tests/features/mcp/live_vocabulary_probe.feature."""

from __future__ import annotations

import threading
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import live_vocabulary as lv
from ster import mcp_context, warmup
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests._fake_endpoint import FakeEndpoint
from tests.unit.test_live_session import SCHEMA_TTL
from tests.unit.test_live_vocabulary import (
    META_TYPES,
    OWL_NS,
    RDF_NS,
    SLOW,
    _asked_types,
    _typed,
)

scenarios("../features/mcp/live_vocabulary_probe.feature")

NS = "https://example.org/zoo#"
DOMAIN = [f"{NS}Animal", f"{NS}Keeper"]
EIGHT, TWENTY, THREE = 8, 20, 3


@pytest.fixture
def ctx() -> Any:
    lv.forget_all()
    state: dict[str, Any] = {"tracker": {"inflight": 0, "peak": 0}}
    yield state
    lv.forget_all()
    if "server" in state:
        state["server"].close()


def _serve(ctx: dict[str, Any], types: list[str], **options: Any) -> None:
    typed = _typed(types, tracker=ctx["tracker"], **options)

    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 200, "text/turtle", SCHEMA_TTL
        return typed(query)

    ctx["types"] = types
    ctx["server"] = FakeEndpoint(reply, threaded=True)


@given("an endpoint listing rdf:Property, owl:Class and two types of its own domain")  # noqa: V103
def meta_and_domain(ctx: dict[str, Any]) -> None:
    _serve(ctx, [f"{RDF_NS}Property", DOMAIN[0], f"{OWL_NS}Class", DOMAIN[1]])


@given("an endpoint listing only owl:Class and rdf:Property")  # noqa: V103
def only_meta(ctx: dict[str, Any]) -> None:
    _serve(ctx, META_TYPES[:2])


@given("an endpoint listing eight types of its own domain, each slow to answer")  # noqa: V103
def eight_slow(ctx: dict[str, Any]) -> None:
    _serve(ctx, [f"{NS}T{i}" for i in range(EIGHT)], slow=SLOW)


@given("an endpoint listing three domain types, one of which fails")  # noqa: V103
def one_fails(ctx: dict[str, Any]) -> None:
    types = [f"{NS}T{i}" for i in range(THREE)]
    ctx["failing"] = types[1]
    _serve(ctx, types, failing=[types[1]])


@given("an endpoint listing twenty types of its own domain")  # noqa: V103
def twenty(ctx: dict[str, Any]) -> None:
    _serve(ctx, [f"{NS}T{i}" for i in range(TWENTY)])


@given("an endpoint listing two types of its own domain")  # noqa: V103
def two_domain(ctx: dict[str, Any]) -> None:
    _serve(ctx, DOMAIN)


@when("an agent asks for the vocabulary")  # noqa: V103
def ask_vocabulary(ctx: dict[str, Any]) -> None:
    ctx["facts"] = lv.facts_of(EndpointSource(ctx["server"].url))


@when("a live session starts and the warm-up finishes")  # noqa: V103
def warm(ctx: dict[str, Any]) -> None:
    ctx["taxonomy"] = ep.load(EndpointSource(ctx["server"].url, live=True)).taxonomy
    warmup._warm(ctx["taxonomy"], threading.Event())
    ctx["sent_before"] = len(ctx["server"].requests)


@then("the predicates of the two domain types were asked for")  # noqa: V103
def domain_asked(ctx: dict[str, Any]) -> None:
    assert sorted(_asked_types(ctx["server"])) == sorted(DOMAIN)


@then("the predicates of rdf:Property and owl:Class were not asked for")  # noqa: V103
def meta_not_asked(ctx: dict[str, Any]) -> None:
    asked = _asked_types(ctx["server"])
    assert f"{RDF_NS}Property" not in asked
    assert f"{OWL_NS}Class" not in asked


@then("the predicates of those types were asked for")  # noqa: V103
def those_asked(ctx: dict[str, Any]) -> None:
    assert sorted(_asked_types(ctx["server"])) == sorted(ctx["types"])


@then("the questions overlapped in time")  # noqa: V103
def overlapped(ctx: dict[str, Any]) -> None:
    assert ctx["tracker"]["peak"] > 1


@then("the vocabulary lists the predicates of every type in the order the endpoint named the types")  # noqa: V103
def in_order(ctx: dict[str, Any]) -> None:
    assert ctx["facts"].predicates == [f"{each}/p" for each in ctx["types"]]


@then("the predicates of the other two types are listed")  # noqa: V103
def others_listed(ctx: dict[str, Any]) -> None:
    expected = [f"{each}/p" for each in ctx["types"] if each != ctx["failing"]]
    assert ctx["facts"].predicates == expected


@then("at most eight predicate questions were sent")  # noqa: V103
def at_most_eight(ctx: dict[str, Any]) -> None:
    assert len(_asked_types(ctx["server"])) == EIGHT


@then("an agent's first vocabulary request sends nothing to the endpoint")  # noqa: V103
def nothing_sent(ctx: dict[str, Any]) -> None:
    mcp_context.vocabulary(ctx["taxonomy"])
    assert len(ctx["server"].requests) == ctx["sent_before"]

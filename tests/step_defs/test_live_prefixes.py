"""BDD step definitions for tests/features/mcp/live_prefixes.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import knowledge, live_vocabulary
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from ster.store import load
from tests.support.fake_endpoint import FakeEndpoint
from tests.support.mcp_calls import call_tool
from tests.unit.test_live_prefixes import NAMESPACES_BODY, NS
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, KEPT_BY, _zoo

scenarios("../features/mcp/live_prefixes.feature")

CHOSEN = "ster_zoo"


@pytest.fixture
def ctx() -> Any:
    live_vocabulary.forget_all()
    state: dict[str, Any] = {"servers": []}
    yield state
    live_vocabulary.forget_all()
    for server in state["servers"]:
        server.close()


def _endpoint(ctx: dict[str, Any], *, keeps_prefix: bool) -> None:
    server = FakeEndpoint(
        _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER], links=[(KEPT_BY, ANIMAL, KEEPER)]),
        threaded=True,
    )
    if keeps_prefix:
        server.get_reply = (200, "application/sparql-results+json", NAMESPACES_BODY)
    ctx["servers"].append(server)
    ctx["server"] = server
    ctx["taxonomy"] = Taxonomy()
    attach_live_endpoint(ctx["taxonomy"], EndpointSource(server.url))


@given("an endpoint that keeps no prefix for its ontology")  # noqa: V103
def keeps_none(ctx: dict[str, Any]) -> None:
    _endpoint(ctx, keeps_prefix=False)


@given("an endpoint that keeps a prefix for its ontology")  # noqa: V103
def keeps_one(ctx: dict[str, Any]) -> None:
    _endpoint(ctx, keeps_prefix=True)


@given("a file whose ontology has its own prefix")  # noqa: V103
def a_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    path = tmp_path / "zoo.ttl"
    path.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        f"@prefix z: <{NS}> .\n"
        "z:Animal a owl:Class . z:Keeper a owl:Class .\n"
    )
    ctx["file"] = load(path)


@when("an agent asks for the vocabulary of a live session")  # noqa: V103
def ask_live(ctx: dict[str, Any]) -> None:
    ctx["answer"] = call_tool(ctx["taxonomy"], "get_vocabulary")


@when("an agent asks for the vocabulary of that file")  # noqa: V103
def ask_file(ctx: dict[str, Any]) -> None:
    ctx["answer"] = knowledge.knowledge_of(ctx["file"]).vocabulary()


@when("an agent runs a query written with the chosen prefix")  # noqa: V103
def run_with_chosen(ctx: dict[str, Any]) -> None:
    call_tool(ctx["taxonomy"], "get_vocabulary")
    ctx["answer"] = call_tool(
        ctx["taxonomy"], "run_sparql", query=f"SELECT ?s WHERE {{ ?s a {CHOSEN}:Animal }} LIMIT 3"
    )


@then("its names are written with a prefix that starts with ster_")  # noqa: V103
def written_with_chosen(ctx: dict[str, Any]) -> None:
    assert f"{CHOSEN}:Animal" in ctx["answer"]["types"]


@then("the vocabulary says that prefix was chosen by ster")  # noqa: V103
def says_chosen(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["generated_prefixes"] == {CHOSEN: NS}


@then("its names are written with the prefix the endpoint keeps")  # noqa: V103
def written_with_kept(ctx: dict[str, Any]) -> None:
    assert "zoo:Animal" in ctx["answer"]["types"]


@then("the vocabulary chose no prefix")  # noqa: V103
def chose_none(ctx: dict[str, Any]) -> None:
    assert "generated_prefixes" not in ctx["answer"]


@then("the endpoint received the query with its prefix declared")  # noqa: V103
def received_declared(ctx: dict[str, Any]) -> None:
    sent = [r["query"] for r in ctx["server"].requests if f"a {CHOSEN}:Animal" in r["query"]]
    assert sent[-1].startswith(f"PREFIX {CHOSEN}: <{NS}>")


@then("the answer says which prefix was declared")  # noqa: V103
def says_declared(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["declared_prefixes"] == [CHOSEN]


@then("no prefix starting with ster_ appears")  # noqa: V103
def no_chosen(ctx: dict[str, Any]) -> None:
    assert not any(prefix.startswith("ster_") for prefix in ctx["answer"]["namespaces"])
